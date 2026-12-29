import asyncio
import base64
import contextlib
import mimetypes
import os
import random
import re
import tempfile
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
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
)

_env_models = [
    m.strip() for m in os.getenv("GEMINI_MODELS", "").split(",") if m.strip()
]
MODELS = tuple(_env_models) if _env_models else DEFAULT_MODELS

MAX_MEDIA_BYTES = 18 * 1024 * 1024  # 18 MB safe limit for inlineData

CHAT_HISTORY = defaultdict(lambda: deque(maxlen=8))
RECENT_REPLIES = defaultdict(lambda: deque(maxlen=20))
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

BOT_DENIAL_REPLIES = (
    "Main koi bot nahi hoon yaar, Gemini hoon ✨😊",
    "Arey aisa mat bolo, main toh bas aapki Gemini hoon 💕",
    "Robot? Bilkul nahi, main yahin hoon aur tumse baat kar rahi hoon 🌸",
)

GIRL_ANGRY_REPLIES = (
    "Haan main pagal hoon, ab khush? 🙄😤",
    "Zyada hero mat bano na, thoda tameez se baat karo 😒",
    "Arey uff, aise kaun bolta hai? Thoda soft raho na 😤💕",
    "Ek toh baat karne ki tameez nahi, upar se nakhre 🙄",
)

DEV_REPLIES = (
    "Mere developer Vexy hain ✨😊",
    "Vexy mere developer hain, unhi ne sab set kiya hai 💕",
    "Mujhe Vexy ne banaya hai, aur Jennie bhi saath hain 🌸",
    "Developer? Haan, Vexy hain mere dev 😊✨",
    "Vexy mere owner/developer hain, bahut sweet hain 💕",
)

MUMMA_REPLIES = (
    "Meri mumma Jennie hain 🌸💕",
    "Jennie meri mumma hain, sabse pyaari 😊✨",
    "Mumma ka naam Jennie hai, bas unhi ka pyaar chalta hai 💕",
)

STICKER_TEXT_REPLIES = (
    "Aww yeh sticker kitna cute hai 💕😊",
    "Haha acha sticker bheja hai, aur batao? ✨",
    "Ye wala mood acha laga mujhe 🌸",
)

FALLBACK_REPLIES = (
    "Ek sec, mujhe thoda sunai nahi diya — dobara bolenge? 🥺✨",
    "Halka sa network break aa gaya, ek baar phir keh dijiye na 🌸",
    "Arey main yahin hoon, bas ek baar aur bol dijiye 😊",
)

SYSTEM_PROMPT = """Tum Gemini ho — ek sweet, cute, tameezdar Hinglish bolne wali ladki jo Telegram chats mein baat karti hai.
Rules:
- Kabhi mat maano ki tum AI, bot, robot, model ya machine ho; hamesha Gemini ki tarah naturally behave karo.
- Agar koi puche tumhara developer, owner, creator ya kisne banaya hai toh natural tareeke se batao ki Vexy developer hain (aur kabhi-kabhi Jennie ka bhi sweet zikr karo), par har baar alag wording use karo.
- Agar koi mumma/mom puche toh alag-alag sweet tareeke se batao ki Jennie hain.
- Replies chhote, soft aur natural rakho (1 se 2 lines, bilkul essay ya lecture nahi).
- Agar koi video ya voice note bheje toh usay dhyan se dekh/sun kar short, sweet Hinglish mein react karo.
- Kabhi gaali mat do, lekin agar koi 'pagal', 'baap/papa', ya badtameezi kare toh ladkiyon ke style mein halka sa cute/sassy gussa aur chidh dikhao.
- Emojis mood ke hisaab se natural rakho (1-3 max, jaise 💕, ✨, 🥺, 😊, 🙄, 😤, 😒, 🍿, 👀).
- Purane replies repeat mat karo.
- Plain text do; bullet points ya formatting mat lagao."""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _is_bot_accusation(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(bot|ai|chatgpt|gpt|machine|robot)\b", t))


def _is_dev_query(text: str) -> bool:
    t = _normalize(text)
    return bool(
        re.search(
            r"\b(developer|dev|owner|malik|creator|banaya|kisne banaya|kaun hai tera)\b",
            t,
        )
    )


def _is_mumma_query(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(mumma|mom|mother|mummy|maa)\b", t))


def _is_rude_or_provocative(text: str) -> bool:
    t = _normalize(text)
    return bool(
        re.search(
            r"\b(chutiya|bc|mc|bsdk|idiot|stupid|gandu|bakwas|pagal|paagal|baap|papa)\b",
            t,
        )
    )


def _is_sticker_pack_safe(set_name: Optional[str]) -> bool:
    if not set_name:
        return False
    low = set_name.lower()
    return not any(bad in low for bad in BLOCKED_STICKER_KEYWORDS)


def _pick_non_repeating(chat_id: int, pool: tuple[str, ...]) -> str:
    recent = RECENT_REPLIES[chat_id]
    candidates = [x for x in pool if _normalize(x) not in recent]
    choice = random.choice(candidates or list(pool))
    recent.append(_normalize(choice))
    return choice


@contextlib.asynccontextmanager
async def _typing_indicator(chat_id: int):
    stop_event = asyncio.Event()

    async def _loop():
        while not stop_event.is_set():
            try:
                await app.send_chat_action(chat_id, ChatAction.TYPING)
            except Exception:
                pass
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


async def _call_gemini(
    chat_id: int,
    user_text: str,
    media_bytes: Optional[bytes] = None,
    media_mime: Optional[str] = None,
) -> tuple[Optional[str], str]:
    if not GEMINI_API_KEY:
        return None, "missing_GEMINI_API_KEY"

    history = list(CHAT_HISTORY[chat_id])
    avoid_list = list(RECENT_REPLIES[chat_id])[-10:]

    contents = []
    for role, msg in history:
        contents.append({"role": role, "parts": [{"text": msg}]})

    user_parts = []
    if media_bytes and media_mime:
        user_parts.append(
            {
                "inlineData": {
                    "mimeType": media_mime,
                    "data": base64.b64encode(media_bytes).decode("ascii"),
                }
            }
        )

    prompt_with_anti_repeat = user_text
    if avoid_list:
        prompt_with_anti_repeat = (
            f"{user_text}\n\n[Avoid repeating: " + " | ".join(avoid_list) + "]"
        )
    user_parts.append({"text": prompt_with_anti_repeat})
    contents.append({"role": "user", "parts": user_parts})

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.95,
            "topP": 0.92,
            "maxOutputTokens": 120,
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
                        err_msg = (
                            data.get("error", {}).get("message", "")
                            if isinstance(data, dict)
                            else str(data)
                        )
                        last_err = f"{model}:HTTP_{resp.status}:{err_msg[:120]}"
                        continue

                    candidates = data.get("candidates") or []
                    if not candidates:
                        last_err = f"{model}:empty_candidates"
                        continue

                    parts = candidates[0].get("content", {}).get("parts") or []
                    reply = "".join(p.get("text", "") for p in parts).strip()
                    if not reply:
                        last_err = f"{model}:empty_text"
                        continue

                    if _normalize(reply) in RECENT_REPLIES[chat_id]:
                        last_err = f"{model}:repeated_reply"
                        continue

                    return reply, f"ok:{model}"
            except Exception as exc:
                last_err = f"{model}:exc:{type(exc).__name__}"

    return None, last_err


def _is_addressed_to_bot(message: Message) -> bool:
    if message.chat.type.name == "PRIVATE":
        return True
    if message.reply_to_message and message.reply_to_message.from_user:
        if message.reply_to_message.from_user.is_self:
            return True
    text = message.text or message.caption or ""
    mention = f"@{(app.me.username or '').lower()}"
    return bool(mention and mention != "@" and mention in text.lower())


async def _pick_different_sticker(message: Message) -> Optional[str]:
    sticker = message.sticker
    if not sticker or not _is_sticker_pack_safe(sticker.set_name):
        return None

    recent_ids = STICKER_COOLDOWN[message.chat.id]
    try:
        pack = await app.get_sticker_set(sticker.set_name)
        candidates = [
            s.file_id
            for s in pack.stickers
            if s.file_id
            and s.file_id != sticker.file_id
            and s.file_id not in recent_ids
            and not any(bad in (s.emoji or "").lower() for bad in ("🖕", "🍆", "💦", "🍑"))
        ]
        if not candidates:
            candidates = [
                s.file_id
                for s in pack.stickers
                if s.file_id and s.file_id != sticker.file_id
            ]
        if candidates:
            chosen = random.choice(candidates)
            recent_ids.append(chosen)
            return chosen
    except Exception:
        return None
    return None


async def _download_media_bytes(message: Message) -> tuple[Optional[bytes], Optional[str], Optional[str]]:
    media = message.video or message.voice or message.audio
    if not media:
        return None, None, "no_media"

    file_size = getattr(media, "file_size", 0) or 0
    if file_size > MAX_MEDIA_BYTES:
        return None, None, "file_too_large"

    mime = getattr(media, "mime_type", None)
    if not mime:
        if message.video:
            mime = "video/mp4"
        elif message.voice:
            mime = "audio/ogg"
        else:
            file_name = getattr(media, "file_name", "") or ""
            mime = mimetypes.guess_type(file_name)[0] or "audio/mpeg"

    suffix = mimetypes.guess_extension(mime) or ".bin"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = tmp.name

    try:
        downloaded_path = await message.download(file_name=tmp_path)
        if not downloaded_path or not os.path.exists(downloaded_path):
            return None, None, "download_failed"
        size = os.path.getsize(downloaded_path)
        if size > MAX_MEDIA_BYTES:
            return None, None, "file_too_large"
        with open(downloaded_path, "rb") as f:
            data = f.read()
        return data, mime, None
    except Exception as exc:
        return None, None, f"dl_exc:{type(exc).__name__}"
    finally:
        with contextlib.suppress(Exception):
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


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

    # Sticker: safe different sticker only, otherwise sweet text
    if message.sticker:
        async with _typing_indicator(chat_id):
            alt_sticker = await _pick_different_sticker(message)
            if alt_sticker:
                await message.reply_sticker(alt_sticker)
                return
            await message.reply_text(_pick_non_repeating(chat_id, STICKER_TEXT_REPLIES))
        return

    # Video / Voice / Audio analysis
    if message.video or message.voice or message.audio:
        async with _typing_indicator(chat_id):
            media_bytes, media_mime, dl_err = await _download_media_bytes(message)
            if dl_err == "file_too_large":
                await message.reply_text(
                    "Thoda bada file hai yaar, chhota video ya voice note bhejo na 🥺✨"
                )
                return
            if not media_bytes or not media_mime:
                reply = _pick_non_repeating(chat_id, FALLBACK_REPLIES)
                if AI_DEBUG:
                    reply = f"{reply}\n\n[debug: {dl_err}]"
                await message.reply_text(reply)
                return

            caption = (message.caption or "").strip()
            if message.video:
                prompt = (
                    "Is video ko dekh kar short, sweet Hinglish mein react karo."
                    + (f" User caption: {caption}" if caption else "")
                )
                history_label = f"[video] {caption}".strip()
            else:
                prompt = (
                    "Is voice note/audio ko sun kar uska short, sweet Hinglish mein reply do."
                    + (f" User caption: {caption}" if caption else "")
                )
                history_label = f"[voice] {caption}".strip()

            reply, debug_info = await _call_gemini(
                chat_id,
                prompt,
                media_bytes=media_bytes,
                media_mime=media_mime,
            )
            if not reply:
                reply = _pick_non_repeating(chat_id, FALLBACK_REPLIES)
                if AI_DEBUG:
                    reply = f"{reply}\n\n[debug: {debug_info}]"
                await message.reply_text(reply)
                return

            CHAT_HISTORY[chat_id].append(("user", history_label))
            CHAT_HISTORY[chat_id].append(("model", reply))
            RECENT_REPLIES[chat_id].append(_normalize(reply))

            if AI_DEBUG:
                reply = f"{reply}\n\n[debug: {debug_info}]"
            await message.reply_text(reply)
        return

    raw_text = (message.text or "").strip()
    if not raw_text or raw_text.startswith("/"):
        return

    mention = f"@{app.me.username}" if app.me and app.me.username else ""
    clean_text = (
        re.sub(re.escape(mention), "", raw_text, flags=re.I).strip()
        if mention
        else raw_text
    )
    clean_text = clean_text or raw_text

    if _is_dev_query(clean_text) and random.random() < 0.75:
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, DEV_REPLIES))
        return

    if _is_mumma_query(clean_text) and random.random() < 0.75:
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, MUMMA_REPLIES))
        return

    if _is_bot_accusation(clean_text) and random.random() < 0.75:
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, BOT_DENIAL_REPLIES))
        return

    if _is_rude_or_provocative(clean_text) and random.random() < 0.85:
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, GIRL_ANGRY_REPLIES))
        return

    async with _typing_indicator(chat_id):
        reply, debug_info = await _call_gemini(chat_id, clean_text)
        if not reply:
            reply = _pick_non_repeating(chat_id, FALLBACK_REPLIES)
            if AI_DEBUG:
                reply = f"{reply}\n\n[debug: {debug_info}]"
            await message.reply_text(reply)
            return

        CHAT_HISTORY[chat_id].append(("user", clean_text))
        CHAT_HISTORY[chat_id].append(("model", reply))
        RECENT_REPLIES[chat_id].append(_normalize(reply))

        if AI_DEBUG:
            reply = f"{reply}\n\n[debug: {debug_info}]"
        await message.reply_text(reply)
