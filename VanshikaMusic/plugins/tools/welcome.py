import html
import inspect
import io
import math
import os
import re
import unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from VanshikaMusic import app
from config import BANNED_USERS

BOT_NAME = "Gemini Music"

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


def _safe_canvas_text(text: str, fallback: str = "Member") -> str:
    if not text:
        return fallback
    # Normalize stylized/fancy Unicode letters into plain ASCII where possible
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if ord(ch) < 128)
    cleaned = re.sub(r"[^A-Za-z0-9 ._\-]", " ", ascii_text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else fallback


def _draw_gemini_star(draw: ImageDraw.ImageDraw, cx: int, cy: int, outer_r: int, fill):
    inner_r = max(4, int(outer_r * 0.24))
    pts = []
    for i in range(8):
        angle = i * (math.pi / 4.0)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    draw.polygon(pts, fill=fill)


def _make_thumbnail_bg(width: int = 1280, height: int = 720) -> Image.Image:
    base = Image.new("RGBA", (width, height), (9, 12, 28, 255))
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)

    gdraw.ellipse((-180, -140, 680, 560), fill=(46, 92, 255, 130))
    gdraw.ellipse((560, -160, 1460, 520), fill=(176, 66, 255, 125))
    gdraw.ellipse((320, 260, 1220, 920), fill=(255, 79, 179, 95))

    glow = glow.filter(ImageFilter.GaussianBlur(radius=95))
    out = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(out)
    _draw_gemini_star(draw, 1175, 115, 28, (140, 225, 255, 230))
    _draw_gemini_star(draw, 1150, 605, 22, (255, 130, 215, 220))
    draw.rounded_rectangle(
        (24, 24, width - 24, height - 24),
        radius=34,
        outline=(155, 140, 255, 140),
        width=3,
    )
    return out


async def _fetch_avatar(client, user) -> Image.Image | None:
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
    except Exception as e:
        print(f"[welcome] avatar error: {e}")
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
    return None


async def create_welcome_thumbnail(client, user, chat_title: str) -> io.BytesIO:
    width, height = 1280, 720
    canvas = _make_thumbnail_bg(width, height)

    av_size = 330
    avatar = await _fetch_avatar(client, user)
    if avatar is None:
        avatar = Image.new("RGBA", (av_size, av_size), (32, 38, 72, 255))
        _draw_gemini_star(
            ImageDraw.Draw(avatar), av_size // 2, av_size // 2, 100, (140, 205, 255, 255)
        )
    else:
        avatar = avatar.resize((av_size, av_size), Image.Resampling.LANCZOS)

    mask = Image.new("L", (av_size, av_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, av_size, av_size), fill=255)

    av_x, av_y = 115, (height - av_size) // 2
    ring_pad = 16
    ring_layer = Image.new(
        "RGBA", (av_size + ring_pad * 2, av_size + ring_pad * 2), (0, 0, 0, 0)
    )
    ImageDraw.Draw(ring_layer).ellipse(
        (0, 0, av_size + ring_pad * 2, av_size + ring_pad * 2),
        outline=(135, 195, 255, 240),
        width=10,
    )
    ring_layer = ring_layer.filter(ImageFilter.GaussianBlur(radius=3))
    canvas.paste(ring_layer, (av_x - ring_pad, av_y - ring_pad), ring_layer)
    canvas.paste(avatar, (av_x, av_y), mask)

    draw = ImageDraw.Draw(canvas)
    tx = 510

    # Username fallback keeps readable text even if display name is 100% symbols
    name_source = user.first_name or user.username or "Member"
    short_name = _safe_canvas_text(name_source, user.username or "Member")[:20]
    short_group = _safe_canvas_text(chat_title or "Group", "Group")[:24]

    f_welcome = _load_font(42)
    f_name = _load_font(82)
    f_id = _load_font(36)
    f_bot = _load_font(34)

    draw.text((tx, 175), f"Welcome to {short_group}", fill=(185, 225, 255, 255), font=f_welcome)
    draw.text((tx, 245), short_name, fill=(255, 255, 255, 255), font=f_name)
    draw.text((tx, 375), f"ID : {user.id}", fill=(225, 195, 255, 255), font=f_id)
    draw.text((tx, 445), BOT_NAME, fill=(130, 215, 255, 255), font=f_bot)

    bio = io.BytesIO()
    bio.name = "welcome_thumb.png"
    canvas.convert("RGB").save(bio, format="PNG", optimize=True)
    bio.seek(0)
    return bio


def _build_add_me_keyboard() -> InlineKeyboardMarkup:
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


@app.on_message(filters.new_chat_members & ~BANNED_USERS)
async def member_welcome(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return

    chat_title = message.chat.title or "this group"
    safe_chat = html.escape(chat_title)
    keyboard = _build_add_me_keyboard()

    for member in message.new_chat_members:
        if member.id == app.id or member.is_deleted:
            continue

        raw_name = (member.first_name or "Member").strip()
        safe_name = html.escape(raw_name)
        mention = f'<a href="tg://user?id={member.id}">{safe_name}</a>'
        username = f"@{member.username}" if member.username else "None"

        caption = (
            f"<blockquote>"
            f"✦ <b>ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ {safe_chat}</b> ✦\n\n"
            f"• <b>ɴᴀᴍᴇ :</b> {mention}\n"
            f"• <b>ᴜsᴇʀɴᴀᴍᴇ :</b> {html.escape(username)}\n"
            f"• <b>ᴜsᴇʀ ɪᴅ :</b> <code>{member.id}</code>\n"
            f"• <b>ʙᴏᴛ :</b> {html.escape(BOT_NAME)}"
            f"</blockquote>"
        )

        thumb = None
        try:
            thumb = await create_welcome_thumbnail(client, member, chat_title)
        except Exception as e:
            print(f"[welcome] thumb error: {e}")

        try:
            if thumb:
                await client.send_photo(
                    chat_id=message.chat.id,
                    photo=thumb,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=keyboard,
                )
            else:
                await client.send_message(
                    chat_id=message.chat.id,
                    text=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=keyboard,
                    disable_web_page_preview=True,
                )
        except Exception as e:
            print(f"[welcome] send error: {e}")
