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
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from VanshikaMusic import app

FONT_CANDIDATES = [
    "assets/font.ttf",
    "assets/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

AVATAR_BG_COLORS = [
    (229, 57, 53, 255),     # 1. Red
    (67, 160, 71, 255),     # 2. Green
    (30, 136, 229, 255),    # 3. Blue
    (251, 140, 0, 255),     # 4. Orange
    (142, 36, 170, 255),    # 5. Purple
    (0, 172, 193, 255),     # 6. Cyan
    (216, 27, 96, 255),     # 7. Pink
    (0, 137, 123, 255),     # 8. Teal
    (94, 53, 177, 255),     # 9. Indigo
    (244, 81, 30, 255),     # 10. Deep Orange
    (124, 179, 66, 255),    # 11. Lime Green
    (57, 73, 171, 255),     # 12. Royal Blue
    (192, 202, 51, 255),    # 13. Yellow Olive
    (109, 76, 65, 255),     # 14. Brown
    (84, 110, 122, 255),    # 15. Slate
    (233, 30, 99, 255),     # 16. Rose
]

_BOT_USERNAME_CACHE: str | None = None
_RECENT_WELCOMES: dict[tuple[int, int], float] = {}


def _seen_welcome(chat_id: int, user_id: int, ttl: float = 12.0) -> bool:
    now = time.monotonic()
    key = (chat_id, user_id)
    last = _RECENT_WELCOMES.get(key, 0.0)
    if now - last < ttl:
        return True
    _RECENT_WELCOMES[key] = now
    return False


def _load_font(size: int):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _raw_user_name(user) -> str:
    if not user:
        return "User"
    full = " ".join(
        p for p in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if p
    ).strip()
    if full:
        return full
    if getattr(user, "username", None):
        return str(user.username)
    return str(getattr(user, "id", "User"))


def _clean_card_text(text: str, fallback: str, limit: int = 28) -> str:
    norm = unicodedata.normalize("NFKC", text or "")
    norm = re.sub(r"[\r\n\t]+", " ", norm)
    cleaned = "".join(
        ch for ch in norm
        if unicodedata.category(ch).startswith(("L", "N")) or ch in " -_.:/()&+"
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip() or fallback
    return (cleaned[:limit] + "…") if len(cleaned) > limit else cleaned


def _avatar_bg_color(entity) -> tuple[int, int, int, int]:
    uid = getattr(entity, "id", None)
    if isinstance(uid, int):
        return AVATAR_BG_COLORS[abs(uid) % len(AVATAR_BG_COLORS)]
    label = _raw_user_name(entity)
    return AVATAR_BG_COLORS[sum(ord(c) for c in label) % len(AVATAR_BG_COLORS)]


def _first_letter(user) -> str:
    for ch in _clean_card_text(_raw_user_name(user), "U", limit=10):
        if ch.isalnum():
            return ch.upper()
    return "U"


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


async def _build_welcome_card(client, chat, user) -> io.BytesIO:
    w, h = 1280, 720
    base = Image.new("RGBA", (w, h), (10, 18, 36, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse((-180, -120, 720, 660), fill=(34, 197, 94, 145))
    g.ellipse((620, 140, 1480, 860), fill=(56, 189, 248, 130))
    canvas = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=110)))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((28, 28, w - 28, h - 28), radius=34, outline=(74, 222, 128, 255), width=5)

    size = 240
    cx, cy = 260, 360
    av = await _get_dp(client, user.id)
    if av is None:
        av = Image.new("RGBA", (size, size), _avatar_bg_color(user))
        d = ImageDraw.Draw(av)
        lf = _load_font(118)
        letter = _first_letter(user)
        lb = d.textbbox((0, 0), letter, font=lf)
        d.text(
            ((size - (lb[2] - lb[0])) // 2, (size - (lb[3] - lb[1])) // 2 - 10),
            letter,
            fill=(255, 255, 255, 255),
            font=lf,
        )
    else:
        uw, uh = av.size
        side = min(uw, uh)
        av = av.crop(((uw - side) // 2, (uh - side) // 2, (uw + side) // 2, (uh + side) // 2)).resize(
            (size, size), Image.Resampling.LANCZOS
        )

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    ring_pad = 12
    ring = Image.new("RGBA", (size + ring_pad * 2, size + ring_pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse(
        (0, 0, size + ring_pad * 2, size + ring_pad * 2), outline=(74, 222, 128, 255), width=10
    )
    ring = ring.filter(ImageFilter.GaussianBlur(radius=2))
    canvas.paste(ring, (cx - size // 2 - ring_pad, cy - size // 2 - ring_pad), ring)
    canvas.paste(av, (cx - size // 2, cy - size // 2), mask)

    draw = ImageDraw.Draw(canvas)
    gc_name = _clean_card_text(getattr(chat, "title", None) or "GC", "GC", 28)
    user_name = _clean_card_text(_raw_user_name(user), "Member", 28)

    draw.text((440, 175), f"Welcome to {gc_name}", fill=(134, 239, 172, 255), font=_load_font(44))
    draw.text((440, 265), user_name, fill=(255, 255, 255, 255), font=_load_font(62))
    draw.text((440, 375), f"ID : {user.id}", fill=(186, 230, 253, 255), font=_load_font(38))
    draw.text((440, 440), "Gemini Music", fill=(226, 232, 240, 255), font=_load_font(34))

    bio = io.BytesIO()
    bio.name = "welcome_card.png"
    canvas.convert("RGB").save(bio, format="PNG", optimize=True)
    bio.seek(0)
    return bio


async def _add_me_kb(client) -> InlineKeyboardMarkup:
    global _BOT_USERNAME_CACHE
    if not _BOT_USERNAME_CACHE:
        try:
            me = getattr(client, "me", None) or await client.get_me()
            _BOT_USERNAME_CACHE = getattr(me, "username", None)
        except Exception:
            _BOT_USERNAME_CACHE = None

    username = (_BOT_USERNAME_CACHE or "GeminiMusicsbot").lstrip("@")
    url = f"https://t.me/{username}?startgroup=true"
    return InlineKeyboardMarkup([[InlineKeyboardButton("✦ ᴀᴅᴅ ᴍᴇ ✦", url=url)]])


def _caption(chat, user) -> str:
    gc = html.escape(getattr(chat, "title", None) or "GC")
    name = html.escape(_raw_user_name(user))
    uid = user.id
    mention = f'<a href="tg://user?id={uid}">{name}</a>'
    username_line = f"@{html.escape(user.username)}" if getattr(user, "username", None) else "—"
    lines = [
        f"<b>✦ WELCOME TO {gc} ✦</b>",
        f"• <b>NAME :</b> {mention}",
        f"• <b>USERNAME :</b> {username_line}",
        f"• <b>USER ID :</b> <code>{uid}</code>",
        "• <b>BOT :</b> Gemini Music",
    ]
    return "<blockquote>" + "\n".join(lines) + "</blockquote>"


async def _send_welcome(client, chat, user):
    if not user or getattr(user, "id", None) is None:
        return
    if _seen_welcome(chat.id, user.id):
        return
    card = await _build_welcome_card(client, chat, user)
    kb = await _add_me_kb(client)
    await client.send_photo(
        chat.id,
        card,
        caption=_caption(chat, user),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


@app.on_chat_member_updated(filters.group, group=1)
async def welcome_watcher(client, update: ChatMemberUpdated):
    try:
        chat = update.chat
        old_m, new_m = update.old_chat_member, update.new_chat_member
        if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP) or not new_m or not new_m.user:
            return

        old_s = getattr(old_m, "status", None)
        new_s = getattr(new_m, "status", None)
        if old_s == new_s:
            return

        joined = old_s in (None, ChatMemberStatus.LEFT, ChatMemberStatus.BANNED) and new_s in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.RESTRICTED,
        )
        if not joined:
            return

        await _send_welcome(client, chat, new_m.user)
    except Exception as e:
        print(f"[welcome_watcher] error: {e}")


@app.on_message(filters.new_chat_members & filters.group, group=1)
async def welcome_new_members_fallback(client, message: Message):
    try:
        for user in message.new_chat_members or []:
            await _send_welcome(client, message.chat, user)
    except Exception as e:
        print(f"[welcome_new_members_fallback] error: {e}")
        
