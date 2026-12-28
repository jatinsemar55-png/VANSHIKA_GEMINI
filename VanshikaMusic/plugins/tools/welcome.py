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

FONT_CANDIDATES = [
    "assets/font.ttf",
    "assets/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

# Full multi-color rotation (no fixed 4-color limit)
GEMINI_THEMES = [
    {"name": "YELLOW",  "bg": (16, 14, 6, 255),  "glow": (255, 200, 20, 155),  "ring": (255, 215, 50, 255),  "accent": (255, 232, 110, 255)},
    {"name": "BLUE",    "bg": (8, 13, 30, 255),  "glow": (36, 136, 255, 160),  "ring": (72, 175, 255, 255),  "accent": (135, 212, 255, 255)},
    {"name": "RED",     "bg": (26, 8, 14, 255),  "glow": (255, 56, 84, 155),   "ring": (255, 78, 108, 255),  "accent": (255, 155, 172, 255)},
    {"name": "GREEN",   "bg": (8, 24, 16, 255),  "glow": (28, 218, 128, 155),  "ring": (56, 238, 152, 255),  "accent": (145, 255, 202, 255)},
    {"name": "ORANGE",  "bg": (28, 14, 6, 255),  "glow": (255, 128, 24, 160),  "ring": (255, 148, 46, 255),  "accent": (255, 194, 122, 255)},
    {"name": "PURPLE",  "bg": (18, 9, 32, 255),  "glow": (156, 72, 255, 160),  "ring": (176, 105, 255, 255), "accent": (216, 175, 255, 255)},
    {"name": "CYAN",    "bg": (7, 22, 28, 255),  "glow": (18, 216, 242, 155),  "ring": (56, 232, 255, 255),  "accent": (155, 246, 255, 255)},
    {"name": "PINK",    "bg": (28, 9, 22, 255),  "glow": (255, 76, 178, 155),  "ring": (255, 108, 198, 255), "accent": (255, 182, 228, 255)},
    {"name": "GOLD",    "bg": (22, 17, 6, 255),  "glow": (235, 176, 42, 155),  "ring": (255, 204, 72, 255),  "accent": (255, 232, 158, 255)},
    {"name": "TEAL",    "bg": (7, 22, 22, 255),  "glow": (20, 196, 172, 155),  "ring": (48, 226, 202, 255),  "accent": (148, 250, 236, 255)},
    {"name": "MAGENTA", "bg": (25, 7, 28, 255),  "glow": (226, 44, 212, 155),  "ring": (246, 82, 230, 255),  "accent": (255, 168, 246, 255)},
    {"name": "LIME",    "bg": (16, 24, 7, 255),  "glow": (158, 235, 34, 150),  "ring": (182, 250, 64, 255),  "accent": (224, 255, 152, 255)},
]

_THEME_INDEX = 0


def _next_theme():
    global _THEME_INDEX
    theme = GEMINI_THEMES[_THEME_INDEX % len(GEMINI_THEMES)]
    _THEME_INDEX += 1
    return theme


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
    step = 4 if (max_size - min_size) >= 32 else 2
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


def _draw_star(draw: ImageDraw.ImageDraw, cx: int, cy: int, outer_r: int, fill):
    inner_r = max(4, int(outer_r * 0.25))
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


async def _fetch_avatar(client, user_id: int) -> Image.Image | None:
    temp_path = None
    try:
        file_id = None
        getter = client.get_chat_photos(user_id, limit=1)
        if inspect.isasyncgen(getter):
            async for photo in getter:
                file_id = getattr(photo, "file_id", None)
                break
        else:
            photos = await getter if inspect.isawaitable(getter) else getter
            if photos:
                file_id = getattr(photos[0], "file_id", None)

        if not file_id:
            chat_obj = await client.get_chat(user_id)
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


async def _build_welcome_card(client, user, chat_title: str) -> io.BytesIO:
    w, h = 1280, 720
    theme = _next_theme()

    base = Image.new("RGBA", (w, h), theme["bg"])
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)

    g.ellipse((-220, -160, 780, 620), fill=theme["glow"])
    g.ellipse((680, 180, 1520, 860), fill=(255, 255, 255, 35))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=105))
    canvas = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((28, 28, w - 28, h - 28), radius=36, outline=theme["ring"], width=5)

    size = 300
    cx, cy = 240, 360
    avatar = await _fetch_avatar(client, user.id)
    if avatar is None:
        avatar = Image.new("RGBA", (size, size), (24, 28, 44, 255))
        _draw_star(ImageDraw.Draw(avatar), size // 2, size // 2, 78, theme["accent"])
    else:
        avatar = avatar.resize((size, size), Image.Resampling.LANCZOS)

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)

    ring_pad = 18
    ring = Image.new("RGBA", (size + ring_pad * 2, size + ring_pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse(
        (0, 0, size + ring_pad * 2, size + ring_pad * 2), outline=theme["ring"], width=14
    )
    ring = ring.filter(ImageFilter.GaussianBlur(radius=3))
    canvas.paste(ring, (cx - size // 2 - ring_pad, cy - size // 2 - ring_pad), ring)
    canvas.paste(avatar, (cx - size // 2, cy - size // 2), mask)

    draw = ImageDraw.Draw(canvas)
    text_x = 460
    max_text_w = w - text_x - 70

    title_text, title_font = _fit_text(
        draw, f"Welcome to {chat_title}", max_width=max_text_w, max_size=42, min_size=24
    )
    draw.text((text_x, 195), title_text, fill=theme["accent"], font=title_font)

    raw_name = " ".join(
        part for part in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if part
    ) or getattr(user, "username", "") or "User"

    if len(raw_name.strip()) <= 10:
        start_sz, min_sz = 92, 54
    elif len(raw_name.strip()) <= 18:
        start_sz, min_sz = 72, 42
    else:
        start_sz, min_sz = 58, 30

    name_text, name_font = _fit_text(
        draw, raw_name, max_width=max_text_w, max_size=start_sz, min_size=min_sz
    )
    draw.text((text_x, 265), name_text, fill=(255, 255, 255, 255), font=name_font)

    id_font = _load_font(34)
    bot_font = _load_font(30)
    draw.text((text_x, 405), f"ID : {user.id}", fill=theme["accent"], font=id_font)
    draw.text((text_x, 460), "Gemini Music", fill=(235, 240, 255, 255), font=bot_font)

    _draw_star(draw, w - 125, 115, 26, theme["ring"])
    _draw_star(draw, w - 125, h - 115, 22, theme["accent"])

    out = io.BytesIO()
    out.name = "welcome.png"
    canvas.convert("RGB").save(out, format="PNG", optimize=True)
    out.seek(0)
    return out


async def _send_welcome(client, chat_id: int, chat_title: str, user):
    safe_chat = html.escape(chat_title or "this group")
    safe_name = html.escape(
        " ".join(
            part for part in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if part
        )
        or "User"
    )
    username = f"@{user.username}" if getattr(user, "username", None) else "None"

    caption = (
        f"<blockquote>"
        f"✦ <b>WELCOME TO {safe_chat}</b> ✦\n\n"
        f"• <b>NAME :</b> <a href=\"tg://user?id={user.id}\">{safe_name}</a>\n"
        f"• <b>USERNAME :</b> {html.escape(username)}\n"
        f"• <b>USER ID :</b> <code>{user.id}</code>\n"
        f"• <b>BOT :</b> Gemini Music"
        f"</blockquote>"
    )

    try:
        card = await _build_welcome_card(client, user, chat_title or "Group")
        await client.send_photo(
            chat_id,
            photo=card,
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=_add_me_keyboard(),
        )
    except Exception:
        await client.send_message(
            chat_id,
            caption,
            parse_mode=ParseMode.HTML,
            reply_markup=_add_me_keyboard(),
        )


@app.on_message(filters.new_chat_members & filters.group & ~BANNED_USERS)
async def auto_welcome_handler(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    chat_title = message.chat.title or "Group"
    for member in message.new_chat_members:
        await _send_welcome(client, message.chat.id, chat_title, member)


@app.on_message(filters.command(["welcome", "testwelcome"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def test_welcome_cmd(client, message: Message):
    if message.from_user:
        try:
            member = await client.get_chat_member(message.chat.id, message.from_user.id)
            if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                return
        except Exception:
            return
    target = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else message.from_user
    if target:
        await _send_welcome(client, message.chat.id, message.chat.title or "Group", target)
