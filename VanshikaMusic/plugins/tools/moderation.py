import html
import inspect
import io
import itertools
import os
import re
import time
import unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from VanshikaMusic import app
from config import BANNED_USERS

WARNS: dict[tuple[int, int], int] = {}
APPROVED: dict[int, set[int]] = {}
ANTI_FORWARD: dict[int, bool] = {}
_RECENT_MOD_EVENTS: dict[tuple[int, int, str], float] = {}
_LAST_ADMIN_ACTION: dict[tuple[int, int], tuple[object, float]] = {}
_BOT_USERNAME_CACHE: str | None = None

FONT_CANDIDATES = [
    "assets/font.ttf",
    "assets/arial.ttf",
    "assets/bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]

PALETTE_ROTATION = [
    {"bg": (28, 7, 13, 255), "glow": (255, 48, 76, 165), "ring": (255, 72, 102, 255), "accent": (255, 155, 172, 255)},
    {"bg": (7, 25, 18, 255), "glow": (24, 224, 134, 160), "ring": (56, 242, 158, 255), "accent": (152, 255, 208, 255)},
    {"bg": (9, 15, 33, 255), "glow": (54, 132, 255, 165), "ring": (92, 172, 255, 255), "accent": (176, 218, 255, 255)},
    {"bg": (29, 17, 6, 255), "glow": (255, 148, 20, 165), "ring": (255, 174, 46, 255), "accent": (255, 218, 138, 255)},
    {"bg": (23, 9, 32, 255), "glow": (174, 66, 255, 165), "ring": (198, 112, 255, 255), "accent": (230, 188, 255, 255)},
    {"bg": (7, 22, 29, 255), "glow": (18, 212, 242, 160), "ring": (56, 232, 255, 255), "accent": (158, 246, 255, 255)},
]
_THEME_CYCLE = itertools.cycle(PALETTE_ROTATION)

AVATAR_BG_COLORS = [
    (229, 57, 53, 255),
    (67, 160, 71, 255),
    (30, 136, 229, 255),
    (251, 140, 0, 255),
    (142, 36, 170, 255),
    (0, 172, 193, 255),
    (216, 27, 96, 255),
    (0, 137, 123, 255),
    (94, 53, 177, 255),
    (244, 81, 30, 255),
    (124, 179, 66, 255),
    (57, 73, 171, 255),
    (192, 202, 51, 255),
    (109, 76, 65, 255),
    (84, 110, 122, 255),
    (233, 30, 99, 255),
]


def _seen_recently(chat_id: int, user_id: int, kind: str, ttl: float = 25.0) -> bool:
    now = time.monotonic()
    key = (chat_id, user_id, kind)
    last = _RECENT_MOD_EVENTS.get(key, 0.0)
    if now - last < ttl:
        return True
    _RECENT_MOD_EVENTS[key] = now
    return False


def _mark_recent(chat_id: int, user_id: int, kind: str):
    _RECENT_MOD_EVENTS[(chat_id, user_id, kind)] = time.monotonic()


def _remember_admin(chat_id: int, user_id: int, admin):
    if admin is not None:
        _LAST_ADMIN_ACTION[(chat_id, user_id)] = (admin, time.monotonic())


def _get_remembered_admin(chat_id: int, user_id: int, ttl: float = 30.0):
    item = _LAST_ADMIN_ACTION.get((chat_id, user_id))
    if not item:
        return None
    admin, ts = item
    if time.monotonic() - ts <= ttl:
        return admin
    return None


def _is_approved(chat_id: int, user_id: int) -> bool:
    return user_id in APPROVED.get(chat_id, set())


def _discover_fonts() -> list[str]:
    found = list(FONT_CANDIDATES)
    if os.path.isdir("assets"):
        for root, _, files in os.walk("assets"):
            for fn in sorted(files):
                if fn.lower().endswith((".ttf", ".otf")):
                    p = os.path.join(root, fn)
                    if p not in found:
                        found.append(p)
    return found


_ALL_FONTS = _discover_fonts()


def _load_font(size: int):
    for p in _ALL_FONTS:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _entity_name(entity, fallback: str = "User") -> str:
    if not entity:
        return fallback
    if getattr(entity, "title", None):
        return str(entity.title).strip()
    full = " ".join(
        p for p in [getattr(entity, "first_name", ""), getattr(entity, "last_name", "")] if p
    ).strip()
    if full:
        return full
    if getattr(entity, "username", None):
        return str(entity.username).strip()
    if getattr(entity, "id", None) is not None:
        return str(entity.id)
    return fallback


def _normalize_card_text(text: str) -> str:
    norm = unicodedata.normalize("NFKC", text or "")
    norm = re.sub(r"[\r\n\t]+", " ", norm)
    out = []
    for ch in norm:
        cat = unicodedata.category(ch)
        if cat.startswith(("L", "N")) and ord(ch) < 0x1F000:
            out.append(ch)
        elif ch in " -_.:/()[]&+":
            out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _short_label(entity, fallback: str = "User", limit: int = 24) -> str:
    raw = _entity_name(entity, fallback)
    cleaned = _normalize_card_text(raw)
    if len(cleaned) < 2 and getattr(entity, "username", None):
        cleaned = _normalize_card_text(str(entity.username))
    if not cleaned:
        uid = getattr(entity, "id", None)
        cleaned = f"{fallback} {uid}" if uid is not None else fallback
    return (cleaned[:limit] + "…") if len(cleaned) > limit else cleaned


def _name_tag(entity) -> str:
    name = html.escape(_entity_name(entity))
    uid = getattr(entity, "id", None)
    return f'<a href="tg://user?id={uid}">{name}</a>' if uid is not None else name


def _avatar_bg_color(entity) -> tuple[int, int, int, int]:
    uid = getattr(entity, "id", None)
    if isinstance(uid, int):
        return AVATAR_BG_COLORS[abs(uid) % len(AVATAR_BG_COLORS)]
    label = _entity_name(entity, "U")
    return AVATAR_BG_COLORS[sum(ord(ch) for ch in label) % len(AVATAR_BG_COLORS)]


def _first_letter(entity, label: str = "U") -> str:
    for ch in _short_label(entity, label, limit=10):
        if ch.isalnum():
            return ch.upper()
    return "U"


async def _is_admin(client, chat_id: int, user_id: int) -> bool:
    try:
        m = await client.get_chat_member(chat_id, user_id)
        return m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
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


async def _get_dp(client, entity_id: int):
    temp_path = None
    try:
        file_id = None
        getter = client.get_chat_photos(entity_id, limit=1)
        if inspect.isasyncgen(getter):
            async for p in getter:
                file_id = getattr(p, "file_id", None)
                break
        else:
            photos = await getter if inspect.isawaitable(getter) else getter
            if photos:
                file_id = getattr(photos[0], "file_id", None)

        if not file_id:
            chat_obj = await client.get_chat(entity_id)
            photo = getattr(chat_obj, "photo", None)
            if photo:
                file_id = getattr(photo, "big_file_id", None) or getattr(photo, "small_file_id", None)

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


def _paste_dp(canvas: Image.Image, av, cx: int, cy: int, size: int, ring, entity, label: str):
    if av is None:
        bg_col = _avatar_bg_color(entity)
        letter = _first_letter(entity, label)
        av = Image.new("RGBA", (size, size), bg_col)
        d = ImageDraw.Draw(av)
        f = _load_font(112)
        bb = d.textbbox((0, 0), letter, font=f)
        d.text(
            ((size - (bb[2] - bb[0])) // 2, (size - (bb[3] - bb[1])) // 2 - 8),
            letter,
            fill=(255, 255, 255, 255),
            font=f,
        )
    else:
        w, h = av.size
        side = min(w, h)
        av = av.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).resize(
            (size, size), Image.Resampling.LANCZOS
        )

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    pad = 12
    ring_img = Image.new("RGBA", (size + pad * 2, size + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(ring_img).ellipse((0, 0, size + pad * 2, size + pad * 2), outline=ring, width=10)
    ring_img = ring_img.filter(ImageFilter.GaussianBlur(radius=2))
    canvas.paste(ring_img, (cx - size // 2 - pad, cy - size // 2 - pad), ring_img)
    canvas.paste(av, (cx - size // 2, cy - size // 2), mask)


async def _build_card(client, title: str, chat, left_entity, right_entity=None) -> io.BytesIO:
    theme = next(_THEME_CYCLE)
    w, h = 1280, 720
    base = Image.new("RGBA", (w, h), theme["bg"])
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse((-180, -140, 760, 660), fill=theme["glow"])
    g.ellipse((580, 120, 1500, 860), fill=theme["glow"])
    canvas = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=110)))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((26, 26, w - 26, h - 26), radius=34, outline=theme["ring"], width=5)

    tf = _load_font(58)
    tb = draw.textbbox((0, 0), title, font=tf)
    draw.text(((w - (tb[2] - tb[0])) // 2, 56), title, fill=(255, 255, 255, 255), font=tf)

    gc_lbl = f"GC: {_short_label(chat, 'GC', 30)}"
    gf = _load_font(34)
    gb = draw.textbbox((0, 0), gc_lbl, font=gf)
    draw.text(((w - (gb[2] - gb[0])) // 2, 132), gc_lbl, fill=theme["accent"], font=gf)

    left_av = await _get_dp(client, left_entity.id) if left_entity else None
    left_lbl = _short_label(left_entity, "Admin", 24)

    if right_entity is not None:
        right_av = await _get_dp(client, right_entity.id)
        right_lbl = _short_label(right_entity, "User", 24)
        _paste_dp(canvas, left_av, 270, 355, 210, (255, 255, 255, 230), left_entity, left_lbl)
        _paste_dp(canvas, right_av, 1010, 355, 210, theme["ring"], right_entity, right_lbl)

        draw = ImageDraw.Draw(canvas)
        af = _load_font(72)
        ab = draw.textbbox((0, 0), "->", font=af)
        draw.text(((w - (ab[2] - ab[0])) // 2, 315), "->", fill=theme["accent"], font=af)

        nf = _load_font(36)
        lb = draw.textbbox((0, 0), left_lbl, font=nf)
        rb = draw.textbbox((0, 0), right_lbl, font=nf)
        draw.text((270 - (lb[2] - lb[0]) // 2, 488), left_lbl, fill=(255, 255, 255, 255), font=nf)
        draw.text((1010 - (rb[2] - rb[0]) // 2, 488), right_lbl, fill=theme["accent"], font=nf)
    else:
        _paste_dp(canvas, left_av, 640, 355, 220, theme["ring"], left_entity, left_lbl)
        draw = ImageDraw.Draw(canvas)
        nf = _load_font(42)
        lb = draw.textbbox((0, 0), left_lbl, font=nf)
        draw.text((640 - (lb[2] - lb[0]) // 2, 492), left_lbl, fill=(255, 255, 255, 255), font=nf)

    ff = _load_font(28)
    fb = draw.textbbox((0, 0), "GEMINI MUSIC • MODERATION", font=ff)
    draw.text(((w - (fb[2] - fb[0])) // 2, 628), "GEMINI MUSIC • MODERATION", fill=theme["accent"], font=ff)

    bio = io.BytesIO()
    bio.name = "mod_card.png"
    canvas.convert("RGB").save(bio, format="PNG", optimize=True)
    bio.seek(0)
    return bio


def _caption(title: str, chat, admin, target=None, extra: str = "", admin_label: str = "Admin") -> str:
    lines = [
        f"<b>✦ {html.escape(title)} ✦</b>",
        f"• <b>GC :</b> {html.escape(_entity_name(chat, 'GC'))}",
    ]
    if admin is not None:
        lines.append(f"• <b>{html.escape(admin_label)} :</b> {_name_tag(admin)}")
    if target is not None:
        lines.append(f"• <b>User :</b> {_name_tag(target)}")
        lines.append(f"• <b>ID :</b> <code>{target.id}</code>")
    if extra:
        lines.append(extra)
    return "<blockquote>" + "\n".join(lines) + "</blockquote>"


async def _add_me_kb(client):
    global _BOT_USERNAME_CACHE
    if not _BOT_USERNAME_CACHE:
        try:
            me = getattr(client, "me", None) or await client.get_me()
            _BOT_USERNAME_CACHE = getattr(me, "username", None)
        except Exception:
            _BOT_USERNAME_CACHE = None
    username = (_BOT_USERNAME_CACHE or "GeminiMusicsbot").lstrip("@")
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("✦ ᴀᴅᴅ ᴍᴇ ✦", url=f"https://t.me/{username}?startgroup=true")]]
    )


def _warn_kb(chat_id: int, user_id: int, count: int):
    if count >= 3:
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton("Unban", callback_data=f"mod_unban:{chat_id}:{user_id}")]]
        )
    if count > 0:
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton("Remove Warn", callback_data=f"mod_remwarn:{chat_id}:{user_id}")]]
        )
    return None


async def _force_delete_cb_message(client, cq: CallbackQuery, chat_id: int):
    msg = cq.message
    if not msg:
        return
    target_chat_id = msg.chat.id if getattr(msg, "chat", None) else chat_id
    msg_id = getattr(msg, "id", None)
    try:
        await msg.delete()
        return
    except Exception as e:
        print(f"[mod_delete] msg.delete failed: {e}")
    if msg_id is not None:
        try:
            await client.delete_messages(target_chat_id, [msg_id])
        except Exception as e:
            print(f"[mod_delete] delete_messages failed: {e}")


async def _resolve_cb_chat(client, cq: CallbackQuery, chat_id: int):
    if cq.message and getattr(cq.message, "chat", None):
        return cq.message.chat
    try:
        return await client.get_chat(chat_id)
    except Exception:
        return None


async def _resolve_cb_target(client, cq: CallbackQuery, user_id: int):
    try:
        return await client.get_users(user_id)
    except Exception:
        if cq.message and getattr(cq.message, "reply_to_message", None):
            return cq.message.reply_to_message.from_user
        return None


async def _send_ban_card(client, chat, admin, target):
    if _seen_recently(chat.id, target.id, "ban"):
        return
    card = await _build_card(client, "BANNED", chat, admin, target)
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Unban", callback_data=f"mod_unban:{chat.id}:{target.id}")]]
    )
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("BANNED", chat, admin, target),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_unban_card(client, chat, admin, target):
    if _seen_recently(chat.id, target.id, "unban"):
        return
    WARNS[(chat.id, target.id)] = 0
    card = await _build_card(client, "USER UNBANNED", chat, admin, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("USER UNBANNED", chat, admin, target, admin_label="Admin"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_mute_card(client, chat, admin, target):
    card = await _build_card(client, "MUTED", chat, admin, target)
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Unmute", callback_data=f"mod_unmute:{chat.id}:{target.id}")]]
    )
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("MUTED", chat, admin, target),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_unmute_card(client, chat, admin, target):
    card = await _build_card(client, "USER UNMUTED", chat, admin, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("USER UNMUTED", chat, admin, target),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_approve_card(client, chat, admin, target):
    card = await _build_card(client, "APPROVED", chat, admin, target)
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Unapprove", callback_data=f"mod_unapprove:{chat.id}:{target.id}")]]
    )
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("APPROVED", chat, admin, target, "• <b>Access :</b> Stickers / Media / Links"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_unapprove_card(client, chat, admin, target):
    card = await _build_card(client, "USER UNAPPROVED", chat, admin, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("USER UNAPPROVED", chat, admin, target),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_unwarn_card(client, chat, admin, target, count: int):
    card = await _build_card(client, "USER UNWARNED", chat, admin, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat.id,
        card,
        caption=_caption("USER UNWARNED", chat, admin, target, f"• <b>Count :</b> <code>{count}/3</code>"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_message(filters.command("ban", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def ban_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    _remember_admin(message.chat.id, target.id, message.from_user)
    _mark_recent(message.chat.id, target.id, "ban")
    await client.ban_chat_member(message.chat.id, target.id)
    card = await _build_card(client, "BANNED", message.chat, message.from_user, target)
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Unban", callback_data=f"mod_unban:{message.chat.id}:{target.id}")]]
    )
    await client.send_photo(
        message.chat.id,
        card,
        caption=_caption("BANNED", message.chat, message.from_user, target),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_message(filters.command("unban", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def unban_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    _remember_admin(message.chat.id, target.id, message.from_user)
    _mark_recent(message.chat.id, target.id, "unban")
    await client.unban_chat_member(message.chat.id, target.id)
    WARNS[(message.chat.id, target.id)] = 0
    card = await _build_card(client, "USER UNBANNED", message.chat, message.from_user, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        message.chat.id,
        card,
        caption=_caption("USER UNBANNED", message.chat, message.from_user, target, admin_label="Admin"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_callback_query(filters.regex(r"^mod_unban:(-?\d+):(\d+)$"), group=-1)
async def mod_unban_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin unban kar sakta hai.", show_alert=True)
    _remember_admin(chat_id, user_id, cq.from_user)
    _mark_recent(chat_id, user_id, "unban")
    await client.unban_chat_member(chat_id, user_id)
    target = await _resolve_cb_target(client, cq, user_id)
    chat_obj = await _resolve_cb_chat(client, cq, chat_id)
    await cq.answer("Unbanned!", show_alert=False)
    await _force_delete_cb_message(client, cq, chat_id)
    WARNS[(chat_id, user_id)] = 0
    if chat_obj is None:
        return
    card = await _build_card(client, "USER UNBANNED", chat_obj, cq.from_user, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat_id,
        card,
        caption=_caption("USER UNBANNED", chat_obj, cq.from_user, target, admin_label="Admin"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_chat_member_updated(filters.group & ~BANNED_USERS)
async def manual_ban_unban_watcher(client, update: ChatMemberUpdated):
    chat = update.chat
    old_m, new_m = update.old_chat_member, update.new_chat_member
    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP) or not new_m or not new_m.user:
        return

    target = new_m.user
    me = getattr(client, "me", None)
    admin = update.from_user
    if me and admin and getattr(admin, "id", None) == me.id:
        admin = _get_remembered_admin(chat.id, target.id)
    elif admin is not None:
        _remember_admin(chat.id, target.id, admin)
    else:
        admin = _get_remembered_admin(chat.id, target.id)

    old_s = getattr(old_m, "status", None)
    new_s = getattr(new_m, "status", None)
    if old_s == new_s:
        return

    if new_s == ChatMemberStatus.BANNED:
        await _send_ban_card(client, chat, admin, target)
    elif old_s == ChatMemberStatus.BANNED and new_s in (
        ChatMemberStatus.LEFT,
        ChatMemberStatus.MEMBER,
        ChatMemberStatus.RESTRICTED,
    ):
        await _send_unban_card(client, chat, admin, target)


@app.on_message(filters.command("mute", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def mute_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    await client.restrict_chat_member(message.chat.id, target.id, ChatPermissions())
    await _send_mute_card(client, message.chat, message.from_user, target)


@app.on_message(filters.command("unmute", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def unmute_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    perms = ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True)
    await client.restrict_chat_member(message.chat.id, target.id, perms)
    await _send_unmute_card(client, message.chat, message.from_user, target)


@app.on_callback_query(filters.regex(r"^mod_unmute:(-?\d+):(\d+)$"), group=-1)
async def mod_unmute_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin unmute kar sakta hai.", show_alert=True)
    perms = ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True)
    await client.restrict_chat_member(chat_id, user_id, perms)
    await cq.answer("Unmuted!", show_alert=False)
    await _force_delete_cb_message(client, cq, chat_id)
    target = await _resolve_cb_target(client, cq, user_id)
    chat_obj = await _resolve_cb_chat(client, cq, chat_id)
    if chat_obj is None:
        return
    await _send_unmute_card(client, chat_obj, cq.from_user, target)


@app.on_message(filters.command("approve", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def approve_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    APPROVED.setdefault(message.chat.id, set()).add(target.id)
    perms = ChatPermissions(
        can_send_messages=True,
        can_send_media_messages=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_send_polls=True,
    )
    try:
        await client.restrict_chat_member(message.chat.id, target.id, perms)
    except Exception:
        pass
    await _send_approve_card(client, message.chat, message.from_user, target)


@app.on_message(filters.command("unapprove", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def unapprove_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    APPROVED.get(message.chat.id, set()).discard(target.id)
    perms = ChatPermissions(can_send_messages=True)
    try:
        await client.restrict_chat_member(message.chat.id, target.id, perms)
    except Exception:
        pass
    await _send_unapprove_card(client, message.chat, message.from_user, target)


@app.on_callback_query(filters.regex(r"^mod_unapprove:(-?\d+):(\d+)$"), group=-1)
async def mod_unapprove_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin unapprove kar sakta hai.", show_alert=True)
    APPROVED.get(chat_id, set()).discard(user_id)
    perms = ChatPermissions(can_send_messages=True)
    try:
        await client.restrict_chat_member(chat_id, user_id, perms)
    except Exception:
        pass
    await cq.answer("Unapproved!", show_alert=False)
    await _force_delete_cb_message(client, cq, chat_id)
    target = await _resolve_cb_target(client, cq, user_id)
    chat_obj = await _resolve_cb_chat(client, cq, chat_id)
    if chat_obj is None:
        return
    await _send_unapprove_card(client, chat_obj, cq.from_user, target)


@app.on_message(filters.command(["warn", "resetwarns"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def warn_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    key = (message.chat.id, target.id)
    if message.command[0].lower() == "resetwarns":
        WARNS[key] = 0
        await _send_unwarn_card(client, message.chat, message.from_user, target, 0)
        return

    count = WARNS.get(key, 0) + 1
    if count >= 3:
        WARNS[key] = 0
        _remember_admin(message.chat.id, target.id, message.from_user)
        _mark_recent(message.chat.id, target.id, "ban")
        await client.ban_chat_member(message.chat.id, target.id)
        title = "WARN 3/3 BAN"
        card = await _build_card(client, title, message.chat, message.from_user, target)
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("Unban", callback_data=f"mod_unban:{message.chat.id}:{target.id}")]]
        )
        await client.send_photo(
            message.chat.id,
            card,
            caption=_caption(title, message.chat, message.from_user, target, "• <b>Count :</b> <code>3/3</code>"),
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        return

    WARNS[key] = count
    title = f"WARN {count}/3"
    card = await _build_card(client, title, message.chat, message.from_user, target)
    kb = _warn_kb(message.chat.id, target.id, count)
    await client.send_photo(
        message.chat.id,
        card,
        caption=_caption(title, message.chat, message.from_user, target, f"• <b>Count :</b> <code>{count}/3</code>"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_callback_query(filters.regex(r"^mod_remwarn:(-?\d+):(\d+)$"), group=-1)
async def mod_remwarn_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin warn remove kar sakta hai.", show_alert=True)
    key = (chat_id, user_id)
    new_count = max(0, WARNS.get(key, 0) - 1)
    WARNS[key] = new_count
    await cq.answer(f"Warn removed! Ab {new_count}/3", show_alert=False)
    await _force_delete_cb_message(client, cq, chat_id)
    target = await _resolve_cb_target(client, cq, user_id)
    chat_obj = await _resolve_cb_chat(client, cq, chat_id)
    if chat_obj is None:
        return
    await _send_unwarn_card(client, chat_obj, cq.from_user, target, new_count)


@app.on_message(filters.command("free", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def free_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give ID.")
    chat_id, user_id = message.chat.id, target.id
    WARNS[(chat_id, user_id)] = 0
    APPROVED.get(chat_id, set()).discard(user_id)
    perms = ChatPermissions(
        can_send_messages=True,
        can_send_media_messages=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_send_polls=True,
    )
    try:
        await client.restrict_chat_member(chat_id, user_id, perms)
    except Exception:
        pass
    card = await _build_card(client, "USER FREE", message.chat, message.from_user, target)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat_id,
        card,
        caption=_caption("USER FREE", message.chat, message.from_user, target, "• <b>Status :</b> Warns / Mute / Approve Cleared"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_message(filters.command("antiforward", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def antiforward_toggle(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    state = not ANTI_FORWARD.get(message.chat.id, False)
    ANTI_FORWARD[message.chat.id] = state
    await message.reply_text(f"Anti-Forward {'ON' if state else 'OFF'}.")


@app.on_message(filters.forwarded & filters.group & ~BANNED_USERS)
async def antiforward_guard(client, message: Message):
    if not ANTI_FORWARD.get(message.chat.id) or not message.from_user:
        return
    if _is_approved(message.chat.id, message.from_user.id):
        return
    if await _is_admin(client, message.chat.id, message.from_user.id):
        return
    try:
        await message.delete()
    except Exception:
        pass
    card = await _build_card(client, "ANTI-FORWARD", message.chat, message.from_user)
    kb = await _add_me_kb(client)
    await client.send_photo(
        message.chat.id,
        card,
        caption=_caption("ANTI-FORWARD", message.chat, None, message.from_user),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_message(filters.command(["pin", "unpin"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def pin_no_card(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message:
        return await message.reply_text("Reply to a message.")
    if message.command[0].lower() == "pin":
        await message.reply_to_message.pin(disable_notification=True)
        await message.reply_text("Pinned.")
    else:
        await message.reply_to_message.unpin()
        await message.reply_text("Unpinned.")
