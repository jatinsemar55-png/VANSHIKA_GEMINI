import io
import os
import random
import tempfile
import textwrap
from typing import Optional

from PIL import Image, ImageDraw, ImageFont
from pyrogram import filters
from pyrogram.types import Message

from VanshikaMusic import app

# Exact 7 color palettes: (name, bg_rgba, border_rgba, text_rgba)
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


def _render_text_sticker_webp(title: str, body: str) -> bytes:
    size = 512
    _, bg, border, fg = random.choice(SEVEN_COLORS)

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded card background
    pad = 24
    radius = 44
    draw.rounded_rectangle(
        (pad, pad, size - pad, size - pad),
        radius=radius,
        fill=bg,
        outline=border,
        width=6,
    )

    title_font = _load_font(30)
    body_font = _load_font(34)

    clean_title = (title or "User").strip()[:28]
    clean_body = " ".join((body or "").strip().split())[:220]

    draw.text((52, 52), clean_title, font=title_font, fill=fg)
    draw.line((52, 98, size - 52, 98), fill=border, width=3)

    wrapped = textwrap.fill(clean_body, width=22)
    lines = wrapped.splitlines()[:7]
    y = 122
    for line in lines:
        draw.text((52, y), line, font=body_font, fill=fg)
        y += 46

    buf = io.BytesIO()
    img.save(buf, format="WEBP", lossless=False, quality=85, method=2)
    return buf.getvalue()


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

    webp_bytes = _render_text_sticker_webp(title, body)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".webp") as tmp:
        tmp.write(webp_bytes)
        path = tmp.name

    try:
        await message.reply_sticker(path, quote=True)
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass
