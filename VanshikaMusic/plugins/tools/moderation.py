import html
import inspect
import io
import os
import re
import time
import unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import (
    ChatMemberUpdated,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from VanshikaMusic import app
from config import BANNED_USERS

FONT_CANDIDATES = [
    "assets/font.ttf",
    "assets/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

ACTION_THEMES = {
    "BANNED": {
        "bg": (28, 7, 13, 255),
        "glow": (255, 48, 76, 165),
        "ring": (255, 72, 102, 255),
        "accent": (255, 155, 172, 255),
    },
    "DBANNED": {
        "bg": (30, 11, 6, 255),
        "glow": (255, 96, 24, 165),
        "ring": (255, 124, 48, 255),
        "accent": (255, 196, 148, 255),
    },
    "UNBANNED": {
        "bg": (7, 25, 18, 255),
        "glow": (24, 224, 134, 160),
        "ring": (56, 242, 158, 255),
        "accent": (152, 255, 208, 255),
    },
    "KICKED": {
        "bg": (29, 17, 6, 255),
        "glow": (255, 148, 20, 165),
        "ring": (255, 174, 46, 255),
        "accent": (255, 218, 138, 255),
    },
    "KICKME": {
        "bg": (7, 22, 29, 255),
        "glow": (18, 212, 242, 160),
        "ring": (56, 232, 255, 255),
        "accent": (158, 246, 255, 255),
    },
    "PROMOTED": {
        "bg": (9, 15, 33, 255),
        "glow": (54, 132, 255, 165),
        "ring": (92, 172, 255, 255),
        "accent": (176, 218, 255, 255),
    },
    "DEMOTED": {
        "bg": (23, 9, 32, 255),
        "glow": (174, 66, 255, 165),
        "ring": (198, 112, 255, 255),
        "accent": (230, 188, 255, 255),
    },
}

_RECENT_MOD_EVENTS: dict[tuple[int, int, str], float] = {}


def _should_skip_duplicate(chat_id: int, user_id: int, action: str, window: float = 8.0) -> bool:
    now = time.monotonic()
    key = (chat_id, user_id, action)
    last = _RECENT_MOD_EVENTS.get(key, 0.0)
    if now - last < window:
        return True
    _RECENT_MOD_EVENTS[key] = now
    return False


def _load_font(size: int):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _clean_name(text: str, fallback: str = "User") -> str:
    if not text:
        return fallback
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if ord(ch) < 128)
    cleaned = re.sub(r"[^A-Za-z0-9 ._\-xX*+]", " ", ascii_text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else fallback


def _fit_text(draw: ImageDraw.ImageDraw, text: str, max_width: int, max_size: int, min_size: int):
    cleaned = _clean_name(text, "User")
    step = 4 if (max_size - min_size) >= 28 else 2
    for size in range(max_size, min_size - 1, -step):
        font = _load_font(size)
        bbox = draw.textbbox((0, 0), cleaned, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return cleaned, font

    font = _load_font(min_size)
    trimmed = cleaned
    while len(trimmed) > 1:
        trimmed = trimmed[:-1].rstrip()
        candidate = trimmed + "..."
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return candidate, font
    return "...", font


def _add_me_keyboard() -> InlineKeyboardMarkup:
    bot_username = getattr(app, "username", None) or "GeminiMusicsbot"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text="Add Me",
                    url=f"https://t.me/{bot_username}?startgroup=true",
                )
            ]
        ]
    )


def _display_name(user) -> str:
    if not user:
        return "User"
    full = " ".join(
        p for p in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if p
    ).strip()
    return full or getattr(user, "username", "") or str(user.id)


def _format_username(entity) -> str:
    uname = getattr(entity, "username", None)
    return f"@{uname}" if uname else "None"


def _user_tag(user) -> str:
    name = html.escape(_display_name(user))
    return f'<a href="tg://user?id={user.id}">{name}</a>'


async def _fetch_avatar(client, user_id: int) -> Image.Image | None:
    temp_path = None
    try:
        chat_obj = await client.get_chat(user_id)
        photo = getattr(chat_obj, "photo", None)
        file_id = None
        if photo:
            file_id = getattr(photo, "big_file_id", None) or getattr(photo, "small_file_id", None)

        if not file_id:
            getter = client.get_chat_photos(user_id, limit=1)
            if inspect.isasyncgen(getter):
                async for p in getter:
                    file_id = getattr(p, "file_id", None)
                    break
            else:
                photos = await getter if inspect.isawaitable(getter) else getter
                if photos:
                    file_id = getattr(photos[0], "file_id", None)

        if not file_id:
            return None

        try:
            bio = await client.download_media(file_id, in_memory=True)
            if bio:
                bio.seek(0)
                return Image.open(bio).convert("RGBA")
        except Exception:
            pass

        temp_path = await client.download_media(file_id)
        if temp_path and os.path.exists(temp_path):
            with Image.open(temp_path) as im:
                return im.convert("RGBA")
    except Exception:
        return None
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
    return None


def _paste_avatar(
    canvas: Image.Image,
    avatar: Image.Image | None,
    cx: int,
    cy: int,
    size: int,
    ring_color,
    fallback_color,
    label: str = "?",
):
    if avatar is None:
        avatar = Image.new("RGBA", (size, size), (24, 28, 44, 255))
        d = ImageDraw.Draw(avatar)
        d.ellipse((18, 18, size - 18, size - 18), fill=fallback_color)
        initials = "".join(part[0].upper() for part in _clean_name(label, "?").split()[:2]) or "?"
        font = _load_font(88)
        bb = d.textbbox((0, 0), initials, font=font)
        d.text(
            ((size - (bb[2] - bb[0])) // 2, (size - (bb[3] - bb[1])) // 2 - 6),
            initials,
            fill=(255, 255, 255, 255),
            font=font,
        )
    else:
        aw, ah = avatar.size
        side = min(aw, ah)
        left = (aw - side) // 2
        top = (ah - side) // 2
        avatar = avatar.crop((left, top, left + side, top + side)).resize(
            (size, size), Image.Resampling.LANCZOS
        )

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)

    pad = 14
    ring = Image.new("RGBA", (size + pad * 2, size + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, size + pad * 2, size + pad * 2), outline=ring_color, width=12)
    ring = ring.filter(ImageFilter.GaussianBlur(radius=2))
    canvas.paste(ring, (cx - size // 2 - pad, cy - size // 2 - pad), ring)
    canvas.paste(avatar, (cx - size // 2, cy - size // 2), mask)


async def _build_mod_card(client, action: str, actor, target) -> io.BytesIO:
    w, h = 1280, 720
    theme = ACTION_THEMES.get(action, ACTION_THEMES["BANNED"])

    base = Image.new("RGBA", (w, h), theme["bg"])
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse((-180, -140, 760, 660), fill=theme["glow"])
    g.ellipse((580, 120, 1500, 860), fill=theme["glow"])
    glow = glow.filter(ImageFilter.GaussianBlur(radius=110))
    canvas = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((26, 26, w - 26, h - 26), radius=34, outline=theme["ring"], width=5)

    title_font = _load_font(66)
    tb = draw.textbbox((0, 0), action, font=title_font)
    draw.text(((w - (tb[2] - tb[0])) // 2, 62), action, fill=(255, 255, 255, 255), font=title_font)

    av_size = 240
    actor_av = await _fetch_avatar(client, actor.id) if actor else None
    target_av = await _fetch_avatar(client, target.id) if target else None

    actor_label = _display_name(actor)
    target_label = _display_name(target)

    _paste_avatar(canvas, actor_av, 270, 325, av_size, (255, 255, 255, 230), theme["accent"], label=actor_label)
    _paste_avatar(canvas, target_av, 1010, 325, av_size, theme["ring"], theme["ring"], label=target_label)

    draw = ImageDraw.Draw(canvas)
    arrow_font = _load_font(74)
    ab = draw.textbbox((0, 0), "->", font=arrow_font)
    draw.text(((w - (ab[2] - ab[0])) // 2, 280), "->", fill=theme["accent"], font=arrow_font)

    actor_name, actor_font = _fit_text(draw, actor_label, max_width=460, max_size=42, min_size=22)
    target_name, target_font = _fit_text(draw, target_label, max_width=460, max_size=42, min_size=22)

    nb1 = draw.textbbox((0, 0), actor_name, font=actor_font)
    draw.text((270 - (nb1[2] - nb1[0]) // 2, 472), actor_name, fill=(255, 255, 255, 255), font=actor_font)

    nb2 = draw.textbbox((0, 0), target_name, font=target_font)
    draw.text((1010 - (nb2[2] - nb2[0]) // 2, 472), target_name, fill=theme["accent"], font=target_font)

    footer_font = _load_font(30)
    fb = draw.textbbox((0, 0), "GEMINI MUSIC • MODERATION", font=footer_font)
    draw.text(((w - (fb[2] - fb[0])) // 2, 622), "GEMINI MUSIC • MODERATION", fill=theme["accent"], font=footer_font)

    out = io.BytesIO()
    out.name = f"{action.lower()}.png"
    canvas.convert("RGB").save(out, format="PNG", optimize=True)
    out.seek(0)
    return out


def _build_caption(chat, action: str, actor, target, extra_line: str = "") -> str:
    chat_title = html.escape(getattr(chat, "title", None) or "Group")
    chat_user = html.escape(_format_username(chat) if getattr(chat, "username", None) else "Private GC")
    actor_tag = _user_tag(actor)
    actor_user = html.escape(_format_username(actor))
    target_tag = _user_tag(target)
    target_user = html.escape(_format_username(target))

    lines = [
        f"✦ <b>{html.escape(action)}</b> ✦",
        f"• <b>GC :</b> {chat_title} (<code>{chat_user}</code>)",
        f"• <b>Admin :</b> {actor_tag} ({actor_user})",
        f"• <b>User :</b> {target_tag} ({target_user})",
        f"• <b>ID :</b> <code>{target.id}</code>",
    ]
    if extra_line:
        lines.append(extra_line)
    return "<blockquote>" + "\n".join(lines) + "</blockquote>"


async def _is_admin(client, chat_id: int, user_id: int) -> bool:
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


async def _resolve_target(client, message: Message):
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user
    if len(message.command) > 1:
        raw = message.command[1].lstrip("@")
        try:
            return await client.get_users(int(raw) if raw.isdigit() else raw)
        except Exception:
            return None
    return None


async def _send_mod_card(client, chat_id: int, action: str, actor, target, text_html: str):
    try:
        card = await _build_mod_card(client, action, actor, target)
        await client.send_photo(
            chat_id,
            photo=card,
            caption=text_html,
            parse_mode=ParseMode.HTML,
            reply_markup=_add_me_keyboard(),
        )
    except Exception:
        await client.send_message(
            chat_id,
            text_html,
            parse_mode=ParseMode.HTML,
            reply_markup=_add_me_keyboard(),
        )


@app.on_message(filters.command(["ban", "dban"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def ban_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or provide @username / ID.")
    is_dban = message.command[0].lower() == "dban"
    if is_dban and message.reply_to_message:
        try:
            await message.reply_to_message.delete()
        except Exception:
            pass
    try:
        action = "DBANNED" if is_dban else "BANNED"
        _should_skip_duplicate(message.chat.id, target.id, action, window=2.0)
        _RECENT_MOD_EVENTS[(message.chat.id, target.id, action)] = time.monotonic()
        await client.ban_chat_member(message.chat.id, target.id)
        caption = _build_caption(message.chat, action, message.from_user, target)
        await _send_mod_card(client, message.chat.id, action, message.from_user, target, caption)
    except Exception as e:
        await message.reply_text(f"Failed: {e}")


@app.on_message(filters.command("unban", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def unban_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or provide @username / ID.")
    try:
        _RECENT_MOD_EVENTS[(message.chat.id, target.id, "UNBANNED")] = time.monotonic()
        await client.unban_chat_member(message.chat.id, target.id)
        caption = _build_caption(message.chat, "UNBANNED", message.from_user, target)
        await _send_mod_card(client, message.chat.id, "UNBANNED", message.from_user, target, caption)
    except Exception as e:
        await message.reply_text(f"Failed: {e}")


@app.on_message(filters.command("kick", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def kick_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or provide @username / ID.")
    try:
        _RECENT_MOD_EVENTS[(message.chat.id, target.id, "KICKED")] = time.monotonic()
        await client.ban_chat_member(message.chat.id, target.id)
        await client.unban_chat_member(message.chat.id, target.id)
        caption = _build_caption(message.chat, "KICKED", message.from_user, target)
        await _send_mod_card(client, message.chat.id, "KICKED", message.from_user, target, caption)
    except Exception as e:
        await message.reply_text(f"Failed: {e}")


@app.on_message(filters.command("kickme", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def kickme_cmd(client, message: Message):
    user = message.from_user
    if not user:
        return
    try:
        _RECENT_MOD_EVENTS[(message.chat.id, user.id, "KICKME")] = time.monotonic()
        await client.ban_chat_member(message.chat.id, user.id)
        await client.unban_chat_member(message.chat.id, user.id)
        caption = _build_caption(message.chat, "KICKME", user, user)
        await _send_mod_card(client, message.chat.id, "KICKME", user, user, caption)
    except Exception as e:
        await message.reply_text(f"Failed: {e}")


@app.on_message(filters.command("promote", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def promote_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or provide @username / ID.")
    title = " ".join(message.command[2:]).strip() if len(message.command) > 2 else "Admin"
    try:
        _RECENT_MOD_EVENTS[(message.chat.id, target.id, "PROMOTED")] = time.monotonic()
        me = await client.get_chat_member(message.chat.id, (await client.get_me()).id)
        privs = me.privileges
        await client.promote_chat_member(message.chat.id, target.id, privileges=privs)
        if title:
            try:
                await client.set_administrator_title(message.chat.id, target.id, title[:16])
            except Exception:
                pass
        extra = f"• <b>Title :</b> {html.escape(title[:16])}"
        caption = _build_caption(message.chat, "PROMOTED", message.from_user, target, extra_line=extra)
        await _send_mod_card(client, message.chat.id, "PROMOTED", message.from_user, target, caption)
    except Exception as e:
        await message.reply_text(f"Failed: {e}")


@app.on_message(filters.command("demote", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def demote_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or provide @username / ID.")
    try:
        _RECENT_MOD_EVENTS[(message.chat.id, target.id, "DEMOTED")] = time.monotonic()
        await client.promote_chat_member(message.chat.id, target.id, privileges=ChatPermissions())
        caption = _build_caption(message.chat, "DEMOTED", message.from_user, target)
        await _send_mod_card(client, message.chat.id, "DEMOTED", message.from_user, target, caption)
    except Exception as e:
        await message.reply_text(f"Failed: {e}")


@app.on_chat_member_updated(filters.group & ~BANNED_USERS)
async def manual_moderation_watcher(client, update: ChatMemberUpdated):
    chat = update.chat
    actor = update.from_user
    old_m = update.old_chat_member
    new_m = update.new_chat_member

    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not new_m or not new_m.user:
        return

    target = new_m.user
    old_status = getattr(old_m, "status", None)
    new_status = getattr(new_m, "status", None)
    if old_status == new_status:
        return

    action = None
    if new_status == ChatMemberStatus.BANNED:
        action = "BANNED"
    elif old_status == ChatMemberStatus.BANNED and new_status == ChatMemberStatus.LEFT:
        action = "UNBANNED"
    elif (
        old_status in (ChatMemberStatus.MEMBER, ChatMemberStatus.RESTRICTED, ChatMemberStatus.ADMINISTRATOR)
        and new_status == ChatMemberStatus.LEFT
    ):
        action = "KICKED"
    elif old_status != ChatMemberStatus.ADMINISTRATOR and new_status == ChatMemberStatus.ADMINISTRATOR:
        action = "PROMOTED"
    elif old_status == ChatMemberStatus.ADMINISTRATOR and new_status != ChatMemberStatus.ADMINISTRATOR:
        action = "DEMOTED"

    if not action or _should_skip_duplicate(chat.id, target.id, action):
        return

    effective_actor = actor or target
    caption = _build_caption(chat, action, effective_actor, target)
    await _send_mod_card(client, chat.id, action, effective_actor, target, caption)
