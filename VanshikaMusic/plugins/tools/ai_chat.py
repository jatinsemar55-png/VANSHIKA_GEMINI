import asyncio
import base64
import contextlib
import mimetypes
import os
import random
import re
import tempfile
import urllib.parse
from collections import defaultdict, deque
from typing import Optional

import aiohttp
from pyrogram import filters
from pyrogram.enums import ChatAction
from pyrogram.types import Message

from VanshikaMusic import app

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
AI_DEBUG = os.getenv("AI_DEBUG", "0").strip() in ("1", "true", "yes", "on")

DEFAULT_MODELS = (
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
)

_env_models = [
    m.strip() for m in os.getenv("GEMINI_MODELS", "").split(",") if m.strip()
]
MODELS = tuple(_env_models) if _env_models else DEFAULT_MODELS

MAX_MEDIA_BYTES = 18 * 1024 * 1024

CHAT_HISTORY = defaultdict(lambda: deque(maxlen=8))
STICKER_COOLDOWN = defaultdict(lambda: deque(maxlen=10))

BLOCKED_STICKER_KEYWORDS = (
    "nsfw",
    "18+",
    "adult",
    "xxx",
    "porn",
    "sex",
    "nude",
    "hentai",
    "erotic",
    "horny",
    "gaali",
    "ganda",
    "bitch",
    "fuck",
    "condom",
)

HINGLISH_WORDS = {
    "kya", "hai", "hain", "hoon", "hu", "kaise", "kaisi", "kaha", "kha", "kyu", "kyun",
    "nhi", "nahi", "haan", "ha", "bhai", "yaar", "tum", "tu", "main", "mein", "mera",
    "meri", "tera", "teri", "apna", "karo", "kar", "raha", "rahi", "tha", "thi", "batao",
    "sunao", "acha", "achha", "theek", "thik", "bura", "maaf", "chalo", "dekho", "bolo",
}

SYSTEM_PROMPT = """Tum Gemini ho — ek bahut friendly, sweet, natural ladki jo Telegram chats mein baat karti hai.
Rules:
- Kabhi mat maano ki tum AI, bot, robot, model ya machine ho; hamesha Gemini ki tarah naturally behave karo.
- Language matching:
  - Proper English mein baat ho toh proper English mein reply do.
  - Hinglish (Roman Hindi) mein baat ho toh natural friendly Hinglish mein reply do.
  - Devanagari Hindi mein baat ho toh shuddh/natural Hindi mein reply do.
- Replies chhote, friendly aur natural rakho (1 se 2 lines).
- Video ya voice note aaye toh usay dekh/sun kar friendly reaction do.
- Emojis soft aur natural rakho (1-2 max).
- Plain text do; bullet points ya formatting mat lagao."""


def _detect_lang(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return "hinglish"
    if re.search(r"[\u0900-\u097F]", t):
        return "hi"
    words = re.findall(r"[a-zA-Z']+", t.lower())
    if words and any(w in HINGLISH_WORDS for w in words):
        return "hinglish"
    return "en"


def _is_sticker_pack_safe(set_name: Optional[str]) -> bool:
    if not set_name:
        return False
    low = set_name.lower()
    return not any(bad in low for bad in BLOCKED_STICKER_KEYWORDS)


@contextlib.asynccontextmanager
async def _typing_indicator(chat_id: int, action: ChatAction = ChatAction.TYPING):
    stop_event = asyncio.Event()

    async def _loop():
        while not stop_event.is_set():
            with contextlib.suppress(Exception):
                await app.send_chat_action(chat_id, action)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=4.0)
            except asyncio.TimeoutError:
                continue

    task = asyncio.create_task(_loop())
    try:
        yield
    finally:
        stop_event.set()
        with contextlib.suppress(Exception):
            await task


async def _generate_dp_bytes(prompt: str) -> tuple[Optional[bytes], str]:
    safe_prompt = (
        f"Clean, aesthetic, high-quality square profile picture DP, safe for all ages: {prompt}"
    )
    timeout = aiohttp.ClientTimeout(total=60)
    errors = []

    async with aiohttp.ClientSession(timeout=timeout) as session:
        if GEMINI_API_KEY:
            gemini_img_url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.5-flash-image:generateContent?key={GEMINI_API_KEY}"
            )
            payload = {
                "contents": [{"parts": [{"text": safe_prompt}]}],
                "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
            }
            try:
                async with session.post(gemini_img_url, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status == 200:
                        candidates = data.get("candidates") or []
                        parts = (
                            (candidates[0].get("content") or {}).get("parts") or []
                            if candidates
                            else []
                        )
                        for p in parts:
                            inline = p.get("inlineData") or p.get("inline_data")
                            if inline and inline.get("data"):
                                return base64.b64decode(inline["data"]), "ok:gemini-2.5-flash-image"
                        errors.append("gemini_img:no_image")
                    else:
                        msg = data.get("error", {}).get("message", "") if isinstance(data, dict) else ""
                        errors.append(f"gemini_img:{resp.status}:{msg[:50]}")
            except Exception as exc:
                errors.append(f"gemini_img:{type(exc).__name__}")

        encoded = urllib.parse.quote(safe_prompt)
        seed = random.randint(1, 999999)
        pollinations_url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width=1024&height=1024&nologo=true&seed={seed}"
        )
        try:
            async with session.get(pollinations_url) as resp:
                if resp.status == 200:
                    img_data = await resp.read()
                    if img_data and len(img_data) > 2000:
                        return img_data, "ok:pollinations"
                errors.append(f"pollinations:{resp.status}")
        except Exception as exc:
            errors.append(f"pollinations:{type(exc).__name__}")

    return None, " | ".join(errors) or "failed"


async def _call_gemini(
    key: tuple[int, int],
    user_text: str,
    lang: str,
    media_bytes: Optional[bytes] = None,
    media_mime: Optional[str] = None,
) -> tuple[Optional[str], str]:
    if not GEMINI_API_KEY:
        return None, "missing_GEMINI_API_KEY"

    history = list(CHAT_HISTORY[key])
    contents = [{"role": r, "parts": [{"text": m}]} for r, m in history]

    lang_note = {
        "en": "Reply in proper English.",
        "hi": "Reply in pure Devanagari Hindi.",
        "hinglish": "Reply in friendly Hinglish.",
    }.get(lang, "Reply in friendly Hinglish.")

    parts = []
    if media_bytes and media_mime:
        parts.append(
            {
                "inlineData": {
                    "mimeType": media_mime,
                    "data": base64.b64encode(media_bytes).decode("ascii"),
                }
            }
        )
    parts.append({"text": f"[{lang_note}]\n{user_text}"})
    contents.append({"role": "user", "parts": parts})

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.9,
            "topP": 0.92,
            "maxOutputTokens": 140,
        },
    }

    last_err = "no_models"
    timeout = aiohttp.ClientTimeout(total=45)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        for model in MODELS:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={GEMINI_API_KEY}"
            )
            try:
                async with session.post(url, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status != 200:
                        msg = data.get("error", {}).get("message", "") if isinstance(data, dict) else ""
                        last_err = f"{model}:HTTP_{resp.status}:{msg[:80]}"
                        continue

                    candidates = data.get("candidates") or []
                    if not candidates:
                        last_err = f"{model}:empty_candidates"
                        continue

                    out_parts = candidates[0].get("content", {}).get("parts") or []
                    reply = "".join(p.get("text", "") for p in out_parts).strip()
                    if reply:
                        return reply, f"ok:{model}"
                    last_err = f"{model}:empty_text"
            except Exception as exc:
                last_err = f"{model}:exc:{type(exc).__name__}"

    return None, last_err


def _is_addressed_to_bot(message: Message) -> bool:
    if message.chat.type.name == "PRIVATE":
        return True
    if message.reply_to_message and message.reply_to_message.from_user:
        if message.reply_to_message.from_user.is_self:
            return True
    text = (message.text or message.caption or "").lower()
    mention = f"@{(app.me.username or '').lower()}"
    if mention and mention != "@" and mention in text:
        return True
    # Trigger even without @tag if "gemini" or "जेमिनी" is in the message
    return bool(re.search(r"\bgemini\b|जेमिनी", text, flags=re.IGNORECASE))


async def _pick_different_sticker(message: Message) -> Optional[str]:
    sticker = message.sticker
    if not sticker or not _is_sticker_pack_safe(sticker.set_name):
        return None

    recent = STICKER_COOLDOWN[message.chat.id]
    try:
        pack = await app.get_sticker_set(sticker.set_name)
        pool = [
            s.file_id
            for s in pack.stickers
            if s.file_id and s.file_id != sticker.file_id and s.file_id not in recent
        ] or [
            s.file_id
            for s in pack.stickers
            if s.file_id and s.file_id != sticker.file_id
        ]
        if pool:
            chosen = random.choice(pool)
            recent.append(chosen)
            return chosen
    except Exception:
        return None
    return None


async def _download_media_bytes(message: Message) -> tuple[Optional[bytes], Optional[str], Optional[str]]:
    media = message.video or message.voice or message.audio
    if not media:
        return None, None, "no_media"
    if (getattr(media, "file_size", 0) or 0) > MAX_MEDIA_BYTES:
        return None, None, "file_too_large"

    mime = getattr(media, "mime_type", None)
    if not mime:
        if message.video:
            mime = "video/mp4"
        elif message.voice:
            mime = "audio/ogg"
        else:
            mime = mimetypes.guess_type(getattr(media, "file_name", "") or "")[0] or "audio/mpeg"

    suffix = mimetypes.guess_extension(mime) or ".bin"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = tmp.name

    try:
        dl = await message.download(file_name=tmp_path)
        if not dl or not os.path.exists(dl):
            return None, None, "download_failed"
        if os.path.getsize(dl) > MAX_MEDIA_BYTES:
            return None, None, "file_too_large"
        with open(dl, "rb") as f:
            return f.read(), mime, None
    except Exception as exc:
        return None, None, f"dl_exc:{type(exc).__name__}"
    finally:
        with contextlib.suppress(Exception):
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


@app.on_message(filters.command(["dp", "draw", "img"]))
async def dp_handler(_, message: Message):
    prompt = message.text.split(None, 1)[1].strip() if len(message.command) > 1 else ""
    if not prompt:
        return await message.reply_text("Usage: /dp cute anime girl dp", quote=True)

    async with _typing_indicator(message.chat.id, ChatAction.UPLOAD_PHOTO):
        img_bytes, info = await _generate_dp_bytes(prompt)
        if not img_bytes:
            return await message.reply_text(f"DP nahi ban paayi: {info[:140]}", quote=True)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
            tmp.write(img_bytes)
            path = tmp.name
        try:
            caption = f"✨ {prompt}" if not AI_DEBUG else f"✨ {prompt}\n[{info}]"
            await message.reply_photo(path, caption=caption, quote=True)
        finally:
            with contextlib.suppress(Exception):
                if os.path.exists(path):
                    os.remove(path)


@app.on_message(
    (filters.text | filters.sticker | filters.video | filters.voice | filters.audio)
    & ~filters.service,
    group=42,
)
async def ai_chat_handler(_, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not _is_addressed_to_bot(message):
        return

    chat_id = message.chat.id
    key = (chat_id, message.from_user.id)

    if message.sticker:
        async with _typing_indicator(chat_id):
            alt = await _pick_different_sticker(message)
            if alt:
                await message.reply_sticker(alt)
            else:
                await message.reply_text("Aww cute sticker! 😊✨")
        return

    if message.video or message.voice or message.audio:
        caption = (message.caption or "").strip()
        lang = _detect_lang(caption) if caption else "hinglish"
        async with _typing_indicator(chat_id):
            data, mime, err = await _download_media_bytes(message)
            if err == "file_too_large":
                return await message.reply_text("Thoda chhota video ya voice note bhejo na 🥺")
            if not data or not mime:
                return await message.reply_text(
                    f"Samajh nahi aaya{f' [{err}]' if AI_DEBUG else ''} 🥺"
                )
            prompt = (
                "Is video ko dekh kar friendly reply do."
                if message.video
                else "Is voice note ko sun kar friendly reply do."
            )
            if caption:
                prompt += f" Caption: {caption}"
            reply, info = await _call_gemini(key, prompt, lang, data, mime)
            if not reply:
                return await message.reply_text(
                    f"Abhi reply nahi de paayi{f' [{info}]' if AI_DEBUG else ''} 🥺"
                )
            CHAT_HISTORY[key].append(("user", caption or "[media]"))
            CHAT_HISTORY[key].append(("model", reply))
            await message.reply_text(f"{reply}\n\n[{info}]" if AI_DEBUG else reply)
        return

    raw_text = (message.text or "").strip()
    if not raw_text or raw_text.startswith("/"):
        return

    mention = f"@{app.me.username}" if app.me and app.me.username else ""
    clean_text = re.sub(re.escape(mention), "", raw_text, flags=re.I).strip() if mention else raw_text
    clean_text = clean_text or raw_text
    lang = _detect_lang(clean_text)

    async with _typing_indicator(chat_id):
        reply, info = await _call_gemini(key, clean_text, lang)
        if not reply:
            return await message.reply_text(
                f"Ek sec, network issue hai{f' [{info}]' if AI_DEBUG else ''} 🥺"
            )
        CHAT_HISTORY[key].append(("user", clean_text))
        CHAT_HISTORY[key].append(("model", reply))
        await message.reply_text(f"{reply}\n\n[{info}]" if AI_DEBUG else reply)
