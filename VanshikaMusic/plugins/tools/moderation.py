import html
import inspect
import io
import math
import os
import re
import unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from VanshikaMusic import app
from config import BANNED_USERS

try:
    from pyrogram.types import ChatPrivileges as AdminRightsClass
except Exception:
    from pyrogram.types import ChatAdministratorRights as AdminRightsClass

FONT_CANDIDATES = [
    "assets/font.ttf",
    "assets/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]


def _load_font(size: int):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _safe_text(text: str, fallback: str = "User") -> str:
    if not text:
        return fallback
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if ord(ch) < 128)
    cleaned = re.sub(r"[^A-Za-z0-9 ._\-]", " ", ascii_text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else fallback


def _draw_star(draw: ImageDraw.ImageDraw, cx: int, cy: int, outer_r: int, fill):
    inner_r = max(4, int(outer_r * 0.24))
    pts = []
    for i in range(8):
        angle = i * (math.pi / 4.0)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    draw.polygon(pts, fill=fill)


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


async def _is_admin(client, chat_id: int, user_id: int) -> bool:
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


async def _resolve_target(client, message: Message):
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user

    parts = (message.text or "").split(None, 2)
    if len(parts) < 2:
        return None

    raw = parts[1].strip()
    try:
        if raw.lstrip("-").isdigit():
            return await client.get_users(int(raw))
        return await client.get_users(raw.lstrip("@"))
    except Exception:
        return None


def _extract_reason(message: Message) -> str:
    if message.reply_to_message:
        parts = (message.text or "").split(None, 1)
        return parts[1].strip() if len(parts) > 1 else ""
    parts = (message.text or "").split(None, 2)
    return parts[2].strip() if len(parts) > 2 else ""


async def _fetch_avatar(client, user) -> Image.Image | None:
    if not user:
        return None
    temp_path = None
    try:
        file_id = None
        getter = client.get_chat_photos(user.id, limit=1)
        if inspect.isasyncgen(getter):
            async for photo in getter:
                file_id = getattr(photo, "file_id", None)
                break
        else:
            photos = await getter if inspect.isawaitable(getter) else getter
            if photos:
                file_id = getattr(photos[0], "file_id", None)

        if not file_id:
            chat_obj = await client.get_chat(user.id)
            if getattr(chat_obj, "photo", None):
                file_id = getattr(chat_obj.photo, "big_file_id", None) or getattr(
                    chat_obj.photo, "small_file_id", None
                )

        if file_id:
            temp_path = await client.download_media(file_id)
            if temp_path and os.path.exists(temp_path):
                return Image.open(temp_path).convert("RGBA")
    except Exception:
        pass
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
    return None


def _paste_ring_avatar(
    canvas: Image.Image, avatar: Image.Image | None, cx: int, cy: int, size: int, ring_rgba
):
    if avatar is None:
        avatar = Image.new("RGBA", (size, size), (32, 38, 72, 255))
        _draw_star(
            ImageDraw.Draw(avatar), size // 2, size // 2, size // 4, (180, 210, 255, 255)
        )
    else:
        avatar = avatar.resize((size, size), Image.Resampling.LANCZOS)

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)

    pad = 16
    ring = Image.new("RGBA", (size + pad * 2, size + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse(
        (0, 0, size + pad * 2, size + pad * 2), outline=ring_rgba, width=12
    )
    ring = ring.filter(ImageFilter.GaussianBlur(radius=3))

    x, y = cx - size // 2, cy - size // 2
    canvas.paste(ring, (x - pad, y - pad), ring)
    canvas.paste(avatar, (x, y), mask)


async def _make_action_thumbnail(
    client, action: str, actor, target, chat_title: str
) -> io.BytesIO:
    w, h = 1280, 720
    base = Image.new("RGBA", (w, h), (9, 12, 28, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)

    palette = {
        "BAN": ((40, 220, 160, 255), (255, 65, 95, 255), "BANNED"),
        "DBAN": ((40, 220, 160, 255), (255, 65, 95, 255), "DELETED & BANNED"),
        "UNBAN": ((40, 220, 160, 255), (80, 185, 255, 255), "UNBANNED"),
        "PROMOTE": ((40, 220, 160, 255), (65, 235, 150, 255), "PROMOTED"),
        "DEMOTE": ((40, 220, 160, 255), (255, 165, 55, 255), "DEMOTED"),
    }
    actor_ring, target_ring, badge = palette.get(
        action, ((40, 220, 160, 255), (255, 65, 95, 255), action)
    )

    g.ellipse((-180, -140, 680, 560), fill=(46, 92, 255, 130))
    g.ellipse((620, -160, 1480, 540), fill=(176, 66, 255, 125))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=95))
    canvas = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(canvas)
    _draw_star(draw, 640, 110, 26, (140, 225, 255, 230))
    draw.rounded_rectangle(
        (24, 24, w - 24, h - 24), radius=34, outline=(155, 140, 255, 140), width=3
    )

    actor_av = await _fetch_avatar(client, actor)
    target_av = await _fetch_avatar(client, target)

    av_size = 250
    _paste_ring_avatar(canvas, actor_av, 270, 330, av_size, actor_ring)
    _paste_ring_avatar(canvas, target_av, 1010, 330, av_size, target_ring)

    draw = ImageDraw.Draw(canvas)
    f_badge = _load_font(54)
    f_sub = _load_font(30)
    f_name = _load_font(34)
    f_handle = _load_font(26)

    draw.text((640, 195), badge, fill=(255, 255, 255, 255), font=f_badge, anchor="mm")
    draw.text((640, 330), "->", fill=(185, 225, 255, 255), font=_load_font(78), anchor="mm")
    draw.text(
        (640, 435),
        _safe_text(chat_title, "Group")[:24],
        fill=(215, 200, 255, 255),
        font=f_sub,
        anchor="mm",
    )

    actor_name = _safe_text(
        getattr(actor, "first_name", None) or getattr(actor, "username", None), "Admin"
    )[:16]
    target_name = _safe_text(
        getattr(target, "first_name", None) or getattr(target, "username", None), "User"
    )[:16]
    actor_user = f"@{actor.username}" if getattr(actor, "username", None) else f"ID:{actor.id}"
    target_user = f"@{target.username}" if getattr(target, "username", None) else f"ID:{target.id}"

    draw.text((270, 505), f"BY: {actor_name}", fill=(140, 255, 205, 255), font=f_name, anchor="mm")
    draw.text((270, 550), actor_user[:22], fill=(170, 235, 210, 255), font=f_handle, anchor="mm")

    draw.text((1010, 505), f"TO: {target_name}", fill=(255, 195, 205, 255), font=f_name, anchor="mm")
    draw.text((1010, 550), target_user[:22], fill=(245, 210, 225, 255), font=f_handle, anchor="mm")

    bio = io.BytesIO()
    bio.name = f"{action.lower()}.png"
    canvas.convert("RGB").save(bio, format="PNG", optimize=True)
    bio.seek(0)
    return bio


async def _send_action_card(client, message: Message, action: str, target, reason: str = ""):
    actor = message.from_user
    chat_title = message.chat.title or "this group"
    keyboard = _add_me_keyboard()

    actor_name = html.escape((getattr(actor, "first_name", None) or "Admin").strip())
    target_name = html.escape((getattr(target, "first_name", None) or "User").strip())
    actor_mention = (
        f'<a href="tg://user?id={actor.id}">{actor_name}</a>' if actor else actor_name
    )
    target_mention = f'<a href="tg://user?id={target.id}">{target_name}</a>'
    actor_user = f"@{actor.username}" if getattr(actor, "username", None) else "None"
    target_user = f"@{target.username}" if getattr(target, "username", None) else "None"

    reason_line = f"\n• <b>REASON :</b> {html.escape(reason)}" if reason else ""
    caption = (
        f"<blockquote>"
        f"✦ <b>{html.escape(action)}</b> ✦\n\n"
        f"• <b>BY :</b> {actor_mention} ({html.escape(actor_user)})\n"
        f"• <b>TARGET :</b> {target_mention}\n"
        f"• <b>USERNAME :</b> {html.escape(target_user)}\n"
        f"• <b>ID :</b> <code>{target.id}</code>"
        f"{reason_line}"
        f"</blockquote>"
    )

    try:
        thumb = await _make_action_thumbnail(client, action, actor, target, chat_title)
        await client.send_photo(
            message.chat.id,
            photo=thumb,
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )
    except Exception:
        await message.reply_text(
            caption, parse_mode=ParseMode.HTML, reply_markup=keyboard
        )


def _build_privileges(promote: bool):
    if promote:
        return AdminRightsClass(
            can_manage_chat=True,
            can_delete_messages=True,
            can_invite_users=True,
            can_pin_messages=True,
            can_manage_video_chats=True,
        )
    return AdminRightsClass(
        can_manage_chat=False,
        can_delete_messages=False,
        can_restrict_members=False,
        can_promote_members=False,
        can_invite_users=False,
        can_pin_messages=False,
        can_manage_video_chats=False,
    )


@app.on_message(filters.command(["ban", "dban"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def ban_cmd(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return await message.reply_text("Only admins can ban users.", reply_markup=_add_me_keyboard())

    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text(
            "Reply to a user or give @username / user ID.", reply_markup=_add_me_keyboard()
        )

    reason = _extract_reason(message)
    action = "DBAN" if message.command == "dban" else "BAN"

    try:
        await client.ban_chat_member(message.chat.id, target.id)
        if message.command == "dban" and message.reply_to_message:
            try:
                await message.reply_to_message.delete()
            except Exception:
                pass
        await _send_action_card(client, message, action, target, reason)
    except Exception as e:
        await message.reply_text(
            f"Ban failed: {html.escape(str(e))}", reply_markup=_add_me_keyboard()
        )


@app.on_message(filters.command(["unban"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def unban_cmd(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return await message.reply_text("Only admins can unban users.", reply_markup=_add_me_keyboard())

    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text(
            "Reply to a user or give @username / user ID.", reply_markup=_add_me_keyboard()
        )

    try:
        await client.unban_chat_member(message.chat.id, target.id)
        await _send_action_card(client, message, "UNBAN", target)
    except Exception as e:
        await message.reply_text(
            f"Unban failed: {html.escape(str(e))}", reply_markup=_add_me_keyboard()
        )


@app.on_message(filters.command(["promote"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def promote_cmd(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return await message.reply_text(
            "Only admins can promote users.", reply_markup=_add_me_keyboard()
        )

    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text(
            "Reply to a user or give @username / user ID.", reply_markup=_add_me_keyboard()
        )

    try:
        privileges = _build_privileges(True)
        await client.promote_chat_member(
            message.chat.id, target.id, privileges=privileges
        )
        await _send_action_card(client, message, "PROMOTE", target)
    except Exception as e:
        await message.reply_text(
            f"Promote failed: {html.escape(str(e))}", reply_markup=_add_me_keyboard()
        )


@app.on_message(filters.command(["demote"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def demote_cmd(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return await message.reply_text(
            "Only admins can demote users.", reply_markup=_add_me_keyboard()
        )

    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text(
            "Reply to a user or give @username / user ID.", reply_markup=_add_me_keyboard()
        )

    try:
        empty = _build_privileges(False)
        await client.promote_chat_member(message.chat.id, target.id, privileges=empty)
        await _send_action_card(client, message, "DEMOTE", target)
    except Exception as e:
        await message.reply_text(
            f"Demote failed: {html.escape(str(e))}", reply_markup=_add_me_keyboard()
        )
