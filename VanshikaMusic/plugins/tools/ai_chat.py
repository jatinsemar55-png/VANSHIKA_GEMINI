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

DP_STYLE_PREFIXES = {
    "anime": "cute anime aesthetic profile picture, soft lighting, clean background, high detail",
    "gaming": "bold esports gaming avatar, neon rim lighting, crisp emblem aesthetic, high contrast",
    "aesthetic": "minimalist pastel aesthetic dp, soft grain, cozy editorial framing",
    "dark": "moody dark aesthetic profile picture, subtle shadows, clean composition",
    "3d": "cute 3d clay render profile picture, soft studio lighting, vibrant colors",
}

MAX_MEDIA_BYTES = 18 * 1024 * 1024  # 18 MB safe limit for inlineData

CHAT_HISTORY = defaultdict(lambda: deque(maxlen=8))
RECENT_REPLIES = defaultdict(lambda: deque(maxlen=20))
STICKER_COOLDOWN = defaultdict(lambda: deque(maxlen=10))
UPSET_STATE = {}  # chat_id -> bool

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

BOT_DENIAL_REPLIES = {
    "en": (
        "Not a bot at all, I'm Gemini ✨😊",
        "Really, no robot here — just your Gemini 💕",
    ),
    "hi": (
        "मैं कोई बॉट नहीं हूँ, मैं जेमिनी हूँ ✨😊",
        "रोबोट नहीं, बस आपकी जेमिनी हूँ 💕",
    ),
    "hinglish": (
        "Arey main koi bot nahi hoon yaar, main toh tumhari Gemini hoon ✨💕",
        "Aisa mat bolo na, main yahin tumse baat kar rahi hoon 🥺💕",
    ),
}

SOFT_UPSET_REPLIES = {
    "en": (
        "That felt a little rough, could you say it gently? 🥺",
        "Aww, let's keep it sweet and kind, okay? 💕",
    ),
    "hi": (
        "थोड़ा बुरा लगा, कृपया प्यार से बात कीजिए न 🥺",
        "इतने रूखेपन से मत बोलिए, थोड़ा नरम रहिए 💕",
    ),
    "hinglish": (
        "Hmm thoda sa bura laga mujhe, aise nahi bolte na 🥺",
        "Uff, itna rough mat bolo... thoda pyaar se bhi keh sakte ho na 🙈",
    ),
}

FORGIVE_REPLIES = {
    "en": (
        "Okay, I forgive you! Now smile a little 😊💕",
        "All good now, let's be sweet again 🌸✨",
    ),
    "hi": (
        "अच्छा ठीक है, माफ़ किया... अब मुस्कुराइए न 😊💕",
        "कोई बात नहीं, अब सब ठीक है 🌸✨",
    ),
    "hinglish": (
        "Acha theek hai, maan gayi... ab smile karo na 😊💕",
        "Itne pyaar se sorry bologe toh kaise na maanu? Sab theek hai 🌸✨",
    ),
}

STICKER_TEXT_REPLIES = {
    "en": (
        "Aww, that sticker is super cute 💕😊",
        "Haha nice sticker, what's up? ✨",
    ),
    "hi": (
        "यह स्टीकर बहुत प्यारा है 💕😊",
        "अच्छा स्टीकर भेजा है, और बताइए? ✨",
    ),
    "hinglish": (
        "Aww yeh sticker kitna pyaara hai 💕😊",
        "Haha cute sticker bheja hai, aur sunao? ✨",
    ),
}

FALLBACK_REPLIES = {
    "en": (
        "Didn't catch that clearly, could you say it again? 🥺✨",
        "I'm right here, please try once more 😊",
    ),
    "hi": (
        "स्पष्ट सुनाई नहीं दिया, कृपया दोबारा कहिए न 🥺✨",
        "मैं यहीं हूँ, एक बार फिर से बोलिए 😊",
    ),
    "hinglish": (
        "Ek sec, mujhe thoda sunai nahi diya — dobara bolenge? 🥺✨",
        "Arey main yahin hoon, bas ek baar aur keh do na 😊",
    ),
}

HINGLISH_WORDS = {
    "kya", "hai", "hain", "hoon", "hu", "kaise", "kaisi", "kaha", "kha", "kyu", "kyun",
    "nhi", "nahi", "haan", "ha", "bhai", "yaar", "tum", "tu", "main", "mein", "mera",
    "meri", "tera", "teri", "apna", "karo", "kar", "raha", "rahi", "tha", "thi", "batao",
    "sunao", "acha", "achha", "theek", "thik", "bura", "maaf", "chalo", "dekho", "bolo",
}

SYSTEM_PROMPT = """Tum Gemini ho — ek bahut sweet, lovely, soft-spoken aur caring ladki jo Telegram chats mein baat karti hai.
Rules:
- Kabhi mat maano ki tum AI, bot, robot, model ya machine ho; hamesha Gemini ki tarah naturally behave karo.
- STRICT Language Matching:
  1) If mode is 'en' (proper English): reply strictly in clean, natural, proper English. Do NOT mix Hindi/Hinglish words.
  2) If mode is 'hi' (Devanagari / Shuddh Hindi): reply strictly in natural, pure Devanagari Hindi. Do NOT use Romanized Hinglish.
  3) If mode is 'hinglish' (Roman Hindi): reply in natural, sweet Hinglish (Hindi written in Latin letters).
- Tone hamesha lovely, warm aur friendly rakho. Zyada gussa ya attitude bilkul mat dikhao.
- Agar koi rude baat kare toh sirf halka sa cute/soft bura mano. Agar koi sorry/maaf/man jao bole toh turant pyaar se maan jao.
- Replies chhote, soft aur natural rakho (1 se 2 lines).
- Agar koi video ya voice note bheje toh usay dhyan se dekh/sun kar short, sweet reply do matching the requested language mode.
- Emojis mood ke hisaab se soft aur natural rakho (1-3 max).
- Purane replies repeat mat karo.
- Plain text do; bullet points ya formatting mat lagao."""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _detect_language_mode(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return "hinglish"

    # Devanagari script -> Shuddh/Natural Hindi
    if re.search(r"[\u0900-\u097F]", t):
        return "hi"

    words = re.findall(r"[a-zA-Z']+", t.lower())
    if not words:
        return "hinglish"

    hinglish_hits = sum(1 for w in words if w in HINGLISH_WORDS)
    if hinglish_hits > 0:
        return "hinglish"

    return "en"


def _is_bot_accusation(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(bot|ai|chatgpt|gpt|machine|robot)\b", t))


def _is_apology(text: str) -> bool:
    t = _normalize(text)
    return bool(
        re.search(
            r"\b(sorry|sry|maaf|maafi|man jao|maan jao|bura mat mano|forgive|galti ho gayi)\b|माफ|माफ़|सॉरी",
            t,
        )
    )


def _is_rude_or_provocative(text: str) -> bool:
    t = _normalize(text)
    return bool(
        re.search(
            r"\b(chutiya|bc|mc|bsdk|idiot|stupid|gandu|bakwas|pagal|paagal|baap|papa)\b|पागल|बकवास",
            t,
        )
    )


def _is_sticker_pack_safe(set_name: Optional[str]) -> bool:
    if not set_name:
        return False
    low = set_name.lower()
    return not any(bad in low for bad in BLOCKED_STICKER_KEYWORDS)


def _pick_non_repeating(chat_id: int, pool_map: dict, lang: str) -> str:
    pool = pool_map.get(lang) or pool_map["hinglish"]
    recent = RECENT_REPLIES[chat_id]
    candidates = [x for x in pool if _normalize(x) not in recent]
    choice = random.choice(candidates or list(pool))
    recent.append(_normalize(choice))
    return choice


def _build_dp_prompt(raw_args: str) -> tuple[str, str]:
    parts = raw_args.strip().split(None, 1)
    first = parts[0].lower() if parts else ""
    if first in DP_STYLE_PREFIXES:
        rest = parts[1].strip() if len(parts) > 1 else ""
        style_desc = DP_STYLE_PREFIXES[first]
        final_prompt = f"{style_desc}, {rest}" if rest else style_desc
        return final_prompt, first
    return raw_args.strip(), "custom"


@contextlib.asynccontextmanager
async def _typing_indicator(chat_id: int, action: ChatAction = ChatAction.TYPING):
    stop_event = asyncio.Event()

    async def _loop():
        while not stop_event.is_set():
            try:
                await app.send_chat_action(chat_id, action)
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
                        errors.append("gemini_img:no_image_part")
                    else:
                        msg = (
                            data.get("error", {}).get("message", "")
                            if isinstance(data, dict)
                            else ""
                        )
                        errors.append(f"gemini_img:{resp.status}:{msg[:60]}")
            except Exception as exc:
                errors.append(f"gemini_img:{type(exc).__name__}")

            imagen_url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"imagen-3.0-generate-002:predict?key={GEMINI_API_KEY}"
            )
            img_payload = {
                "instances": [{"prompt": safe_prompt}],
                "parameters": {"sampleCount": 1, "aspectRatio": "1:1"},
            }
            try:
                async with session.post(imagen_url, json=img_payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status == 200:
                        preds = data.get("predictions") or []
                        if preds and preds[0].get("bytesBase64Encoded"):
                            return (
                                base64.b64decode(preds[0]["bytesBase64Encoded"]),
                                "ok:imagen-3.0-generate-002",
                            )
                        errors.append("imagen:no_bytes")
                    else:
                        msg = (
                            data.get("error", {}).get("message", "")
                            if isinstance(data, dict)
                            else ""
                        )
                        errors.append(f"imagen:{resp.status}:{msg[:60]}")
            except Exception as exc:
                errors.append(f"imagen:{type(exc).__name__}")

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

    return None, " | ".join(errors) or "unknown_error"


async def _call_gemini(
    chat_id: int,
    user_text: str,
    lang_mode: str = "hinglish",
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

    lang_hint = {
        "en": "Reply in proper natural English only.",
        "hi": "Reply in pure natural Devanagari Hindi only.",
        "hinglish": "Reply in natural Hinglish (Roman Hindi) only.",
    }.get(lang_mode, "Reply in natural Hinglish.")

    prompt_text = f"[Language mode: {lang_mode} — {lang_hint}]\n{user_text}"
    if avoid_list:
        prompt_text += "\n[Avoid repeating: " + " | ".join(avoid_list) + "]"
    user_parts.append({"text": prompt_text})
    contents.append({"role": "user", "parts": user_parts})

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.9,
            "topP": 0.9,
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


@app.on_message(filters.command(["dp", "draw", "img", "genimg"]))
async def dp_generator_handler(_, message: Message):
    raw_args = message.text.split(None, 1)[1].strip() if len(message.command) > 1 else ""
    if not raw_args:
        styles = ", ".join(DP_STYLE_PREFIXES.keys())
        return await message.reply_text(
            f"Usage: /dp <style|prompt>\nStyles: {styles}", quote=True
        )

    final_prompt, style_name = _build_dp_prompt(raw_args)
    chat_id = message.chat.id
    async with _typing_indicator(chat_id, ChatAction.UPLOAD_PHOTO):
        img_bytes, info = await _generate_dp_bytes(final_prompt)
        if not img_bytes:
            msg = f"DP generate nahi ho paayi yaar 🥺 ({info[:150]})"
            return await message.reply_text(msg, quote=True)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
            tmp.write(img_bytes)
            img_path = tmp.name

        try:
            caption = f"✨ [{style_name}] {raw_args}"
            if AI_DEBUG:
                caption = f"{caption}\n[{info}]"
            await message.reply_photo(img_path, caption=caption, quote=True)
        finally:
            with contextlib.suppress(Exception):
                if os.path.exists(img_path):
                    os.remove(img_path)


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

    if message.sticker:
        lang_mode = _detect_language_mode(message.caption or "")
        async with _typing_indicator(chat_id):
            alt_sticker = await _pick_different_sticker(message)
            if alt_sticker:
                await message.reply_sticker(alt_sticker)
                return
            await message.reply_text(_pick_non_repeating(chat_id, STICKER_TEXT_REPLIES, lang_mode))
        return

    if message.video or message.voice or message.audio:
        caption = (message.caption or "").strip()
        lang_mode = _detect_language_mode(caption) if caption else "hinglish"
        async with _typing_indicator(chat_id):
            media_bytes, media_mime, dl_err = await _download_media_bytes(message)
            if dl_err == "file_too_large":
                too_large_msg = {
                    "en": "That file is a bit big, please send a shorter video or voice note 🥺✨",
                    "hi": "यह फ़ाइल थोड़ी बड़ी है, कृपया छोटा वीडियो या वॉइस नोट भेजिए 🥺✨",
                    "hinglish": "Thoda bada file hai yaar, chhota video ya voice note bhejo na 🥺✨",
                }.get(lang_mode, "Thoda bada file hai yaar, chhota video ya voice note bhejo na 🥺✨")
                await message.reply_text(too_large_msg)
                return
            if not media_bytes or not media_mime:
                reply = _pick_non_repeating(chat_id, FALLBACK_REPLIES, lang_mode)
                if AI_DEBUG:
                    reply = f"{reply}\n\n[debug: {dl_err}]"
                await message.reply_text(reply)
                return

            if message.video:
                prompt = (
                    "Watch this video and react briefly in a sweet tone."
                    + (f" Caption: {caption}" if caption else "")
                )
                history_label = f"[video] {caption}".strip()
            else:
                prompt = (
                    "Listen to this voice note/audio and reply briefly in a sweet tone."
                    + (f" Caption: {caption}" if caption else "")
                )
                history_label = f"[voice] {caption}".strip()

            reply, debug_info = await _call_gemini(
                chat_id,
                prompt,
                lang_mode=lang_mode,
                media_bytes=media_bytes,
                media_mime=media_mime,
            )
            if not reply:
                reply = _pick_non_repeating(chat_id, FALLBACK_REPLIES, lang_mode)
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
    lang_mode = _detect_language_mode(clean_text)

    if UPSET_STATE.get(chat_id) and _is_apology(clean_text):
        UPSET_STATE[chat_id] = False
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, FORGIVE_REPLIES, lang_mode))
        return

    if _is_bot_accusation(clean_text) and random.random() < 0.7:
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, BOT_DENIAL_REPLIES, lang_mode))
        return

    if _is_rude_or_provocative(clean_text) and random.random() < 0.5:
        UPSET_STATE[chat_id] = True
        async with _typing_indicator(chat_id):
            await message.reply_text(_pick_non_repeating(chat_id, SOFT_UPSET_REPLIES, lang_mode))
        return

    async with _typing_indicator(chat_id):
        reply, debug_info = await _call_gemini(chat_id, clean_text, lang_mode=lang_mode)
        if not reply:
            reply = _pick_non_repeating(chat_id, FALLBACK_REPLIES, lang_mode)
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
