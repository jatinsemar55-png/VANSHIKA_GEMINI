import asyncio
import contextlib
import html
import io
import os
import random
import tempfile
import time
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup, Message

from VanshikaMusic import app

WELCOME_ENABLED: Dict[int, bool] = {}
# (chat_id, user_id) -> last_welcomed_timestamp (prevents double-send, allows rejoin after cooldown)
_RECENT_WELCOMES: Dict[Tuple[int, int], float] = {}
_AVATAR_CACHE: Dict[int, Tuple[float, bytes]] = {}

SIXTEEN_THEMES: Tuple[Tuple[str, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]], ...] = (
    ("Red", (135, 14, 30), (35, 6, 16), (255, 72, 104)),
    ("Green", (16, 118, 60), (6, 34, 24), (56, 238, 138)),
    ("Blue", (20, 62, 168), (8, 18, 58), (78, 154, 255)),
    ("Purple", (96, 26, 164), (24, 8, 54), (186, 98, 255)),
    ("Cyan", (10, 126, 160), (6, 34, 58), (56, 232, 255)),
    ("Gold", (162, 104, 12), (44, 26, 6), (255, 204, 56)),
    ("Pink", (168, 26, 104), (46, 8, 36), (255, 92, 176)),
    ("Teal", (12, 122, 112), (6, 32, 36), (52, 235, 214)),
    ("Orange", (178, 66, 14), (46, 16, 6), (255, 132, 48)),
    ("Indigo", (42, 34, 148), (12, 10, 46), (116, 112, 255)),
    ("Lime", (98, 144, 14), (24, 40, 6), (178, 245, 56)),
    ("Coral", (172, 50, 48), (44, 12, 18), (255, 106, 98)),
    ("Magenta", (144, 16, 136), (36, 6, 42), (246, 72, 232)),
    ("Sky", (24, 106, 190), (10, 30, 66), (102, 196, 255)),
    ("Violet", (112, 34, 178), (26, 8, 58), (198, 108, 255)),
    ("Emerald", (10, 138, 92), (6, 36, 32), (42, 242, 168)),
)


def _is_enabled(chat_id: int) -> bool:
    return WELCOME_ENABLED.get(chat_id, True)


def _should_welcome(chat_id: int, user_id: int, cooldown: float = 6.0) -> bool:
    now = time.monotonic()
    key = (chat_id, user_id)
    last = _RECENT_WELCOMES.get(key, 0.0)
    if now - last < cooldown:
        return False
    _RECENT_WELCOMES[key] = now
    return True


def _small_caps(text: str) -> str:
    mapping = {
        "a": "ᴀ", "b": "ʙ", "c": "ᴄ", "d": "ᴅ", "e": "ᴇ", "f": "ꜰ", "g": "ɢ",
        "h": "ʜ", "i": "ɪ", "j": "ᴊ", "k": "ᴋ", "l": "ʟ", "m": "ᴍ", "n": "ɴ",
        "o": "ᴏ", "p": "ᴘ", "q": "ǫ", "r": "ʀ", "s": "ꜱ", "t": "ᴛ", "u": "ᴜ",
        "v": "ᴠ", "w": "ᴡ", "x": "x", "y": "ʏ", "z": "ᴢ",
    }
    return "".join(mapping.get(ch.lower(), ch) for ch in text)


def _build_add_me_keyboard() -> InlineKeyboardMarkup:
    username = (app.me.username or "").lstrip("@") if app.me else ""
    url = f"https://t.me/{username}?startgroup=true" if username else "https://t.me/"
    return InlineKeyboardMarkup([[InlineKeyboardButton("✦ ADD ME ✦", url=url)]])


async def _download_file_id_bytes(file_id: str) -> Optional[bytes]:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
            tmp_path = tmp.name
        dl = await asyncio.wait_for(app.download_media(file_id, file_name=tmp_path), timeout=6.0)
        target = dl or tmp_path
        if target and os.path.exists(target) and os.path.getsize(target) > 0:
            with open(target, "rb") as f:
                return f.read()
    except Exception:
        return None
    finally:
        if tmp_path:
            with contextlib.suppress(Exception):
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
    return None


async def _fetch_avatar_bytes(user_id: int, chat_id: int) -> Optional[bytes]:
    now = time.monotonic()
    cached = _AVATAR_CACHE.get(user_id)
    if cached and (now - cached[0]) < 300:
        return cached[1]

    data = None
    with contextlib.suppress(Exception):
        chat = await asyncio.wait_for(app.get_chat(user_id), timeout=4.0)
        photo = getattr(chat, "photo", None)
        file_id = getattr(photo, "big_file_id", None) or getattr(photo, "small_file_id", None)
        if file_id:
            data = await _download_file_id_bytes(file_id)

    if not data:
        with contextlib.suppress(Exception):
            gchat = await asyncio.wait_for(app.get_chat(chat_id), timeout=4.0)
            gphoto = getattr(gchat, "photo", None)
            gfile_id = getattr(gphoto, "big_file_id", None) or getattr(gphoto, "small_file_id", None)
            if gfile_id:
                data = await _download_file_id_bytes(gfile_id)

    if data:
        _AVATAR_CACHE[user_id] = (now, data)
    return data


def _render_dp_only_thumbnail(avatar_bytes: Optional[bytes]) -> bytes:
    w, h = 1280, 720
    _, top_rgb, bottom_rgb, glow_rgb = random.choice(SIXTEEN_THEMES)

    bg = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    bdraw = ImageDraw.Draw(bg)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] * (1 - t) + bottom_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bottom_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bottom_rgb[2] * t)
        bdraw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    dp_size = 380
    cx, cy = w // 2, h // 2
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((cx - 265, cy - 265, cx + 265, cy + 265), fill=(*glow_rgb, 190))
    gdraw.ellipse((cx - 215, cy - 215, cx + 215, cy + 215), fill=(*glow_rgb, 240))
    glow = glow.filter(ImageFilter.GaussianBlur(50))
    canvas = Image.alpha_composite(bg, glow)

    mask = Image.new("L", (dp_size, dp_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, dp_size, dp_size), fill=255)

    dp_layer = None
    if avatar_bytes:
        with contextlib.suppress(Exception):
            src = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            sw, sh = src.size
            side = min(sw, sh)
            left = (sw - side) // 2
            top = (sh - side) // 2
            src = src.crop((left, top, left + side, top + side)).resize((dp_size, dp_size), Image.Resampling.BILINEAR)
            dp_layer = src

    if dp_layer is None:
        dp_layer = Image.new("RGBA", (dp_size, dp_size), (*glow_rgb, 160))

    canvas.paste(dp_layer, (cx - dp_size // 2, cy - dp_size // 2), mask)

    ring = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(ring)
    rdraw.ellipse(
        (cx - dp_size // 2 - 8, cy - dp_size // 2 - 8, cx + dp_size // 2 + 8, cy + dp_size // 2 + 8),
        outline=(*glow_rgb, 255),
        width=8,
    )
    canvas = Image.alpha_composite(canvas, ring)

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="JPEG", quality=88)
    return out.getvalue()


def _format_quote_caption(chat_title: str, member) -> str:
    safe_title = html.escape(chat_title or "GROUP")
    name = html.escape(member.first_name or "User")
    user_id = member.id
    username_line = f"@{html.escape(member.username)}" if getattr(member, "username", None) else "None"
    return (
        f"✦ <b>{_small_caps('WELCOME TO')} {safe_title}</b> ✦\n"
        f"<blockquote>"
        f"╭─ <b>{_small_caps('NAME')}</b> ✧ <code>{name}</code>\n"
        f"│  <b>{_small_caps('ID')}</b> ✧ <code>{user_id}</code>\n"
        f"╰─ <b>{_small_caps('USERNAME')}</b> ✧ {username_line}"
        f"</blockquote>"
    )


async def _send_welcome_to_chat(chat_id: int, chat_title: str, member, reply_to_message: Optional[Message] = None) -> None:
    caption = _format_quote_caption(chat_title, member)
    keyboard = _build_add_me_keyboard()
    avatar_bytes = await _fetch_avatar_bytes(member.id, chat_id)

    thumb_bytes = await asyncio.to_thread(_render_dp_only_thumbnail, avatar_bytes)
    photo_io = io.BytesIO(thumb_bytes)
    photo_io.name = "welcome.jpg"

    try:
        if reply_to_message:
            await reply_to_message.reply_photo(
                photo=photo_io,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
                quote=True,
            )
        else:
            await app.send_photo(
                chat_id=chat_id,
                photo=photo_io,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )
    except Exception:
        if reply_to_message:
            await reply_to_message.reply_text(
                text=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
                quote=True,
            )
        else:
            await app.send_message(
                chat_id=chat_id,
                text=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )


@app.on_message(filters.new_chat_members & filters.group, group=55)
async def welcome_new_members(_, message: Message):
    if not _is_enabled(message.chat.id):
        return
    chat_title = message.chat.title or "GROUP"
    for member in message.new_chat_members or []:
        if not member or member.is_self:
            continue
        if not _should_welcome(message.chat.id, member.id):
            continue
        asyncio.create_task(_send_welcome_to_chat(message.chat.id, chat_title, member, reply_to_message=message))


@app.on_chat_member_updated(filters.group, group=56)
async def welcome_member_updated(_, update: ChatMemberUpdated):
    if not _is_enabled(update.chat.id):
        return
    new_m = update.new_chat_member
    old_m = update.old_chat_member
    if not new_m or new_m.status != ChatMemberStatus.MEMBER:
        return
    # Allow fresh joins AND leave->rejoin transitions
    if old_m and old_m.status == ChatMemberStatus.MEMBER:
        return
    member = new_m.user
    if not member or member.is_self:
        return
    if not _should_welcome(update.chat.id, member.id):
        return
    chat_title = update.chat.title or "GROUP"
    asyncio.create_task(_send_welcome_to_chat(update.chat.id, chat_title, member))


@app.on_message(filters.command(["wel", "welcome"]) & filters.group)
async def welcome_toggle_cmd(_, message: Message):
    chat_id = message.chat.id
    if message.from_user:
        with contextlib.suppress(Exception):
            member = await app.get_chat_member(chat_id, message.from_user.id)
            if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                return await message.reply_text("Sirf admins welcome toggle kar sakte hain.", quote=True)

    if len(message.command) > 1:
        arg = message.command[1].strip().lower()
        if arg in ("on", "enable", "1"):
            WELCOME_ENABLED[chat_id] = True
        elif arg in ("off", "disable", "0"):
            WELCOME_ENABLED[chat_id] = False
        else:
            return await message.reply_text("Use: /wel on या /wel off", quote=True)
    else:
        WELCOME_ENABLED[chat_id] = not _is_enabled(chat_id)

    state = "ON ✅" if _is_enabled(chat_id) else "OFF ❌"
    await message.reply_text(f"Welcome message: <b>{state}</b>", parse_mode=ParseMode.HTML, quote=True)


@app.on_message(filters.command("weltest") & filters.group)
async def welcome_test_cmd(_, message: Message):
    target = (
        message.reply_to_message.from_user
        if (message.reply_to_message and message.reply_to_message.from_user)
        else message.from_user
    )
    if target:
        await _send_welcome_to_chat(message.chat.id, message.chat.title or "GROUP", target, reply_to_message=message)
        
