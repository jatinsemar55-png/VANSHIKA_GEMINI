import html
import inspect
import io
import itertools
import os
import re
import unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from VanshikaMusic import app

FONT_CANDIDATES = [
    "assets/font.ttf",
    "assets/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

PALETTE_ROTATION = [
    {"bg": (28, 7, 13, 255), "glow": (255, 48, 76, 165), "ring": (255, 72, 102, 255), "accent": (255, 155, 172, 255)},
    {"bg": (7, 25, 18, 255), "glow": (24, 224, 134, 160), "ring": (56, 242, 158, 255), "accent": (152, 255, 208, 255)},
    {"bg": (9, 15, 33, 255), "glow": (54, 132, 255, 165), "ring": (92, 172, 255, 255), "accent": (176, 218, 255, 255)},
    {"bg": (29, 17, 6, 255), "glow": (255, 148, 20, 165), "ring": (255, 174, 46, 255), "accent": (255, 218, 138, 255)},
    {"bg": (23, 9, 32, 255), "glow": (174, 66, 255, 165), "ring": (198, 112, 255, 255), "accent": (230, 188, 255, 255)},
    {"bg": (7, 22, 29, 255), "glow": (18, 212, 242, 160), "ring": (56, 232, 255, 255), "accent": (158, 246, 255, 255)},
    {"bg": (31, 26, 6, 255), "glow": (250, 204, 21, 160), "ring": (253, 224, 71, 255), "accent": (254, 240, 138, 255)},
    {"bg": (32, 9, 23, 255), "glow": (236, 72, 153, 165), "ring": (244, 114, 182, 255), "accent": (251, 207, 232, 255)},
    {"bg": (8, 27, 25, 255), "glow": (20, 184, 166, 160), "ring": (45, 212, 191, 255), "accent": (153, 246, 228, 255)},
    {"bg": (30, 11, 6, 255), "glow": (249, 115, 22, 165), "ring": (251, 146, 60, 255), "accent": (254, 215, 170, 255)},
    {"bg": (18, 12, 36, 255), "glow": (129, 140, 248, 165), "ring": (165, 180, 252, 255), "accent": (224, 231, 255, 255)},
    {"bg": (22, 27, 10, 255), "glow": (163, 230, 53, 155), "ring": (190, 242, 100, 255), "accent": (236, 252, 203, 255)},
]
_THEME_CYCLE = itertools.cycle(PALETTE_ROTATION)


def next_theme():
    return next(_THEME_CYCLE)


def load_font(size: int):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def clean_name(text: str, fallback: str = "User") -> str:
    if not text:
        return fallback
    norm = unicodedata.normalize("NFKD", text)
    ascii_txt = "".join(c for c in norm if ord(c) < 128)
    cleaned = re.sub(r"[^A-Za-z0-9 ._\-xX*+]", " ", ascii_txt)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or fallback


def display_name(entity) -> str:
    if not entity:
        return "User"
    if getattr(entity, "title", None):
        return entity.title
    full = " ".join(
        p for p in [getattr(entity, "first_name", ""), getattr(entity, "last_name", "")] if p
    ).strip()
    return full or getattr(entity, "username", "") or str(getattr(entity, "id", "User"))


def format_username(entity) -> str:
    uname = getattr(entity, "username", None)
    return f"@{uname}" if uname else "None"


def user_tag(user) -> str:
    return f'<a href="tg://user?id={user.id}">{html.escape(display_name(user))}</a>'


def action_keyboard(extra_buttons: list[list[InlineKeyboardButton]] | None = None) -> InlineKeyboardMarkup | None:
    rows = list(extra_buttons or [])
    return InlineKeyboardMarkup(rows) if rows else None


async def fetch_avatar(client, entity_id: int) -> Image.Image | None:
    temp_path = None
    try:
        chat_obj = await client.get_chat(entity_id)
        photo = getattr(chat_obj, "photo", None)
        file_id = getattr(photo, "big_file_id", None) or getattr(photo, "small_file_id", None) if photo else None

        if not file_id:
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


def _paste_avatar(canvas: Image.Image, av: Image.Image | None, cx: int, cy: int, size: int, ring_col, fb_col, label: str):
    if av is None:
        av = Image.new("RGBA", (size, size), (24, 28, 44, 255))
        d = ImageDraw.Draw(av)
        d.ellipse((18, 18, size - 18, size - 18), fill=fb_col)
        initials = "".join(w[0].upper() for w in clean_name(label, "?").split()[:2]) or "?"
        font = load_font(88)
        bb = d.textbbox((0, 0), initials, font=font)
        d.text(((size - (bb[2] - bb[0])) // 2, (size - (bb[3] - bb[1])) // 2 - 6), initials, fill=(255, 255, 255, 255), font=font)
    else:
        aw, ah = av.size
        side = min(aw, ah)
        av = av.crop(((aw - side) // 2, (ah - side) // 2, (aw + side) // 2, (ah + side) // 2)).resize((size, size), Image.Resampling.LANCZOS)

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    pad = 14
    ring = Image.new("RGBA", (size + pad * 2, size + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, size + pad * 2, size + pad * 2), outline=ring_col, width=12)
    ring = ring.filter(ImageFilter.GaussianBlur(radius=2))
    canvas.paste(ring, (cx - size // 2 - pad, cy - size // 2 - pad), ring)
    canvas.paste(av, (cx - size // 2, cy - size // 2), mask)


async def build_card(client, title: str, left_entity, right_entity=None) -> io.BytesIO:
    w, h = 1280, 720
    theme = next_theme()

    base = Image.new("RGBA", (w, h), theme["bg"])
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse((-180, -140, 760, 660), fill=theme["glow"])
    g.ellipse((580, 120, 1500, 860), fill=theme["glow"])
    canvas = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=110)))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((26, 26, w - 26, h - 26), radius=34, outline=theme["ring"], width=5)

    t_font = load_font(64)
    tb = draw.textbbox((0, 0), title, font=t_font)
    draw.text(((w - (tb[2] - tb[0])) // 2, 60), title, fill=(255, 255, 255, 255), font=t_font)

    left_av = await fetch_avatar(client, left_entity.id) if left_entity else None
    left_lbl = display_name(left_entity)

    if right_entity is not None:
        right_av = await fetch_avatar(client, right_entity.id)
        right_lbl = display_name(right_entity)
        _paste_avatar(canvas, left_av, 270, 325, 240, (255, 255, 255, 230), theme["accent"], left_lbl)
        _paste_avatar(canvas, right_av, 1010, 325, 240, theme["ring"], theme["ring"], right_lbl)
        draw = ImageDraw.Draw(canvas)
        arrow_f = load_font(74)
        ab = draw.textbbox((0, 0), "->", font=arrow_f)
        draw.text(((w - (ab[2] - ab[0])) // 2, 280), "->", fill=theme["accent"], font=arrow_f)

        l_txt = clean_name(left_lbl, "Admin")[:22]
        r_txt = clean_name(right_lbl, "User")[:22]
        lf, rf = load_font(40), load_font(40)
        lb, rb = draw.textbbox((0, 0), l_txt, font=lf), draw.textbbox((0, 0), r_txt, font=rf)
        draw.text((270 - (lb[2] - lb[0]) // 2, 472), l_txt, fill=(255, 255, 255, 255), font=lf)
        draw.text((1010 - (rb[2] - rb[0]) // 2, 472), r_txt, fill=theme["accent"], font=rf)
    else:
        _paste_avatar(canvas, left_av, 640, 325, 250, theme["ring"], theme["ring"], left_lbl)
        draw = ImageDraw.Draw(canvas)
        l_txt = clean_name(left_lbl, "Group")[:28]
        lf = load_font(44)
        lb = draw.textbbox((0, 0), l_txt, font=lf)
        draw.text((640 - (lb[2] - lb[0]) // 2, 478), l_txt, fill=(255, 255, 255, 255), font=lf)

    ff = load_font(30)
    fb = draw.textbbox((0, 0), "GEMINI MUSIC • EVENTS", font=ff)
    draw.text(((w - (fb[2] - fb[0])) // 2, 622), "GEMINI MUSIC • EVENTS", fill=theme["accent"], font=ff)

    out = io.BytesIO()
    out.name = "card.png"
    canvas.convert("RGB").save(out, format="PNG", optimize=True)
    out.seek(0)
    return out
