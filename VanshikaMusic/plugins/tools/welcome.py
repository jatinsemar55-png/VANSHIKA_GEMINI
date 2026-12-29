import contextlib
import html
import io
import math
import os
import random
import tempfile
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from VanshikaMusic import app

WELCOME_ENABLED: Dict[int, bool] = {}

# 16 colorful themes: (name, top_rgb, bottom_rgb, glow_rgb, accent_rgb)
SIXTEEN_THEMES: Tuple[Tuple[str, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]], ...] = (
    ("Red", (120, 12, 28), (32, 6, 16), (255, 72, 104), (255, 195, 205)),
    ("Green", (14, 110, 56), (6, 32, 24), (56, 238, 138), (195, 255, 222)),
    ("Blue", (18, 56, 156), (8, 16, 54), (78, 154, 255), (198, 228, 255)),
    ("Purple", (88, 24, 152), (24, 8, 52), (186, 98, 255), (235, 205, 255)),
    ("Cyan", (10, 116, 148), (6, 32, 54), (56, 232, 255), (196, 248, 255)),
    ("Gold", (148, 96, 10), (42, 24, 6), (255, 204, 56), (255, 240, 185)),
    ("Pink", (156, 24, 96), (44, 8, 34), (255, 92, 176), (255, 208, 234)),
    ("Teal", (12, 112, 104), (6, 30, 34), (52, 235, 214), (196, 255, 246)),
    ("Orange", (166, 62, 14), (44, 16, 6), (255, 132, 48), (255, 218, 188)),
    ("Indigo", (38, 32, 138), (12, 10, 44), (116, 112, 255), (212, 210, 255)),
    ("Lime", (92, 134, 14), (24, 38, 6), (178, 245, 56), (232, 255, 190)),
    ("Coral", (162, 48, 46), (42, 12, 18), (255, 106, 98), (255, 212, 208)),
    ("Magenta", (134, 16, 126), (34, 6, 40), (246, 72, 232), (252, 204, 248)),
    ("Sky", (24, 98, 178), (10, 28, 62), (102, 196, 255), (214, 242, 255)),
    ("Violet", (104, 32, 166), (26, 8, 56), (198, 108, 255), (238, 210, 255)),
    ("Emerald", (10, 128, 86), (6, 34, 30), (42, 242, 168), (196, 255, 232)),
)

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            with contextlib.suppress(Exception):
                return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _fit_text(draw: ImageDraw.ImageDraw, text: str, max_width: int, start_size: int, min_size: int = 20) -> Tuple[str, ImageFont.ImageFont]:
    clean = " ".join((text or "").split()).strip() or "User"
    for size in range(start_size, min_size - 1, -2):
        font = _load_font(size)
        bbox = draw.textbbox((0, 0), clean, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return clean, font

    font = _load_font(min_size)
    trimmed = clean
    while len(trimmed) > 2:
        trimmed = trimmed[:-1]
        candidate = trimmed.rstrip() + "…"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return candidate, font
    return "User", font


def _make_gradient_bg(w: int, h: int, top_rgb: Tuple[int, int, int], bottom_rgb: Tuple[int, int, int], glow_rgb: Tuple[int, int, int]) -> Image.Image:
    base = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    draw = ImageDraw.Draw(base)

    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] * (1 - t) + bottom_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bottom_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bottom_rgb[2] * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((-120, -140, 560, 540), fill=(*glow_rgb, 95))
    gdraw.ellipse((w - 520, h - 460, w + 180, h + 180), fill=(*glow_rgb, 75))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    return Image.alpha_composite(base, glow)


def _make_circle_avatar(avatar_bytes: Optional[bytes], fallback_label: str, size: int, ring_rgb: Tuple[int, int, int]) -> Image.Image:
    if avatar_bytes:
        try:
            src = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            src = src.resize((size, size), Image.Resampling.LANCZOS)
        except Exception:
            src = None
    else:
        src = None

    if src is None:
        src = Image.new("RGBA", (size, size), (35, 38, 56, 255))
        sdraw = ImageDraw.Draw(src)
        label, font = _fit_text(sdraw, fallback_label[:2].upper() or "U", size - 40, int(size * 0.42), 28)
        bbox = sdraw.textbbox((0, 0), label, font=font)
        tx = (size - (bbox[2] - bbox[0])) // 2 - bbox[0]
        ty = (size - (bbox[3] - bbox[1])) // 2 - bbox[1]
        sdraw.text((tx, ty), label, font=font, fill=(255, 255, 255, 255))

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)

    out_size = size + 24
    out = Image.new("RGBA", (out_size, out_size), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(out)
    odraw.ellipse((2, 2, out_size - 2, out_size - 2), outline=(*ring_rgb, 230), width=10)
    out.paste(src, (12, 12), mask)
    return out


async def _fetch_user_avatar_bytes(user_id: int) -> Optional[bytes]:
    tmp_path = None
    try:
        async for photo in app.get_chat_photos(user_id, limit=1):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
                tmp_path = tmp.name
            dl = await app.download_media(photo.file_id, file_name=tmp_path)
            target = dl or tmp_path
            if target and os.path.exists(target):
                with open(target, "rb") as f:
                    return f.read()
            break
    except Exception:
        return None
    finally:
        if tmp_path:
            with contextlib.suppress(Exception):
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
    return None


def _render_welcome_banner(chat_title: str, name: str, username: str, user_id: int, avatar_bytes: Optional[bytes]) -> bytes:
    w, h = 1280, 720
    theme_name, top_rgb, bottom_rgb, glow_rgb, accent_rgb = random.choice(SIXTEEN_THEMES)
    canvas = _make_gradient_bg(w, h, top_rgb, bottom_rgb, glow_rgb)
    draw = ImageDraw.Draw(canvas)

    # Glass card container
    draw.rounded_rectangle((46, 46, w - 46, h - 46), radius=42, fill=(10, 12, 22, 120), outline=(*accent_rgb, 90), width=3)

    # Circular DP on left
    avatar = _make_circle_avatar(avatar_bytes, name, 320, glow_rgb)
    canvas.paste(avatar, (105, 190), avatar)

    # Text block on right (strictly bounded inside card)
    text_x = 490
    max_w = w - text_x - 95

    header_txt, header_font = _fit_text(draw, f"WELCOME • {chat_title}", max_w, 42, 24)
    draw.text((text_x, 150), header_txt, font=header_font, fill=(*accent_rgb, 255))

    name_txt, name_font = _fit_text(draw, name, max_w, 68, 30)
    draw.text((text_x, 228), name_txt, font=name_font, fill=(255, 255, 255, 255))

    handle = f"@{username.lstrip('@')}" if username else "No Username"
    user_txt, user_font = _fit_text(draw, handle, max_w, 40, 22)
    draw.text((text_x, 336), user_txt, font=user_font, fill=(*glow_rgb, 255))

    id_txt, id_font = _fit_text(draw, f"ID: {user_id}", max_w, 36, 22)
    draw.text((text_x, 406), id_txt, font=id_font, fill=(235, 240, 250, 240))

    badge_txt, badge_font = _fit_text(draw, f"THEME: {theme_name.upper()}", max_w, 26, 18)
    draw.text((text_x, 495), badge_txt, font=badge_font, fill=(*accent_rgb, 210))

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="JPEG", quality=92)
    return out.getvalue()


def _small_caps(text: str) -> str:
    mapping = {
        "a": "ᴀ", "b": "ʙ", "c": "ᴄ", "d": "ᴅ", "e": "ᴇ", "f": "ꜰ", "g": "ɢ",
        "h": "ʜ", "i": "ɪ", "j": "ᴊ", "k": "ᴋ", "l": "ʟ", "m": "ᴍ", "n": "ɴ",
        "o": "ᴏ", "p": "ᴘ", "q": "ǫ", "r": "ʀ", "s": "ꜱ", "t": "ᴛ", "u": "ᴜ",
        "v": "ᴠ", "w": "ᴡ", "x": "x", "y": "ʏ", "z": "ᴢ",
    }
    return "".join(mapping.get(ch.lower(), ch) for ch in text)


def _is_enabled(chat_id: int) -> bool:
    return WELCOME_ENABLED.get(chat_id, True)


def _build_add_me_keyboard() -> InlineKeyboardMarkup:
    username = (app.me.username or "").lstrip("@") if app.me else ""
    url = f"https://t.me/{username}?startgroup=true" if username else "https://t.me/"
    return InlineKeyboardMarkup([[InlineKeyboardButton("✦ ADD ME", url=url)]])


def _format_caption(message: Message, member) -> str:
    chat_title = html.escape(message.chat.title or "GROUP")
    name = html.escape(member.first_name or "User")
    user_id = member.id
    username_line = f"@{html.escape(member.username)}" if getattr(member, "username", None) else "None"
    return (
        f"💐 <b>{_small_caps('WELCOME TO')} {chat_title}</b> 🥂\n"
        f"<blockquote>"
        f"<b>{_small_caps('NAME')}</b> ✧ 「{name}」\n"
        f"<b>{_small_caps('ID')}</b> ✧ <code>{user_id}</code>\n"
        f"<b>{_small_caps('USERNAME')}</b> ✧ {username_line}"
        f"</blockquote>"
    )


async def _send_welcome(message: Message, member) -> None:
    caption = _format_caption(message, member)
    keyboard = _build_add_me_keyboard()
    avatar_bytes = await _fetch_user_avatar_bytes(member.id)

    banner_bytes = _render_welcome_banner(
        chat_title=message.chat.title or "GROUP",
        name=member.first_name or "User",
        username=getattr(member, "username", "") or "",
        user_id=member.id,
        avatar_bytes=avatar_bytes,
    )
    photo_io = io.BytesIO(banner_bytes)
    photo_io.name = "welcome.jpg"

    try:
        await message.reply_photo(
            photo=photo_io,
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
            quote=True,
        )
    except Exception:
        await message.reply_text(
            text=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
            quote=True,
        )


@app.on_message(filters.new_chat_members & filters.group)
async def welcome_new_members(_, message: Message):
    if not _is_enabled(message.chat.id):
        return
    for member in message.new_chat_members:
        if member:
            await _send_welcome(message, member)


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
        await _send_welcome(message, target)
