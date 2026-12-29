import io
import os
import random
import textwrap

from PIL import Image, ImageDraw, ImageFont
from pyrogram import filters
from pyrogram.types import Message

from VanshikaMusic import app

SEVEN_COLORS = [
    ("Red", (215, 48, 64, 255), (255, 130, 145, 255), (255, 255, 255, 255)),
    ("Orange", (235, 110, 32, 255), (255, 185, 110, 255), (255, 255, 255, 255)),
    ("Yellow", (232, 195, 28, 255), (255, 238, 130, 255), (25, 25, 25, 255)),
    ("Green", (32, 168, 92, 255), (120, 235, 165, 255), (255, 255, 255, 255)),
    ("Cyan", (18, 165, 198, 255), (125, 232, 255, 255), (20, 25, 30, 255)),
    ("Blue", (45, 95, 225, 255), (135, 175, 255, 255), (255, 255, 255, 255)),
    ("Violet", (128, 62, 215, 255), (195, 150, 255, 255), (255, 255, 255, 255)),
]

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _render_text_sticker_bytes(title: str, body: str) -> bytes:
    _, bg, border, fg = random.choice(SEVEN_COLORS)

    # Keep within Telegram's 512x512 sticker bounds
    width, height = 512, 512
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = 24
    draw.rounded_rectangle(
        (pad, pad, width - pad, height - pad),
        radius=44,
        fill=bg,
        outline=border,
        width=6,
    )

    title_font = _load_font(30)
    body_font = _load_font(34)

    clean_title = (title or "User").strip()[:28]
    clean_body = " ".join((body or "").strip().split())[:220]

    draw.text((52, 52), clean_title, font=title_font, fill=fg)
    draw.line((52, 98, width - 52, 98), fill=border, width=3)

    lines = textwrap.fill(clean_body, width=22).splitlines()[:7]
    y = 122
    for line in lines:
        draw.text((52, y), line, font=body_font, fill=fg)
        y += 46

    for quality in (75, 55, 35):
        buf = io.BytesIO()
        img.save(buf, format="WEBP", lossless=False, quality=quality, method=4)
        data = buf.getvalue()
        if len(data) <= 500 * 1024:
            return data
    return data


@app.on_message(filters.command("s"))
async def sticker_quote_cmd(_, message: Message):
    if not message.reply_to_message:
        return await message.reply_text("Reply to a message!", quote=True)

    target = message.reply_to_message
    body = (target.text or target.caption or "").strip()
    if not body:
        return await message.reply_text("Reply to a message!", quote=True)

    title = (
        target.from_user.first_name
        if target.from_user and target.from_user.first_name
        else (target.chat.title if target.chat else "User")
    )

    sticker_io = io.BytesIO(_render_text_sticker_bytes(title, body))
    sticker_io.name = "quote_sticker.webp"

    try:
        await message.reply_sticker(sticker_io, quote=True)
    except Exception as exc:
        sticker_io.seek(0)
        try:
            await message.reply_photo(sticker_io, caption=f"{title}: {body[:120]}", quote=True)
        except Exception:
            await message.reply_text(f"Sticker error: {type(exc).__name__}: {str(exc)[:120]}", quote=True)
