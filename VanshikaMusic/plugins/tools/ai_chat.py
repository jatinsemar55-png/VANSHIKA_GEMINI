import os
import random
import re
from collections import defaultdict, deque
from typing import Optional

import aiohttp
from pyrogram import filters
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

# Per-chat short memory & anti-repeat replies
CHAT_HISTORY = defaultdict(lambda: deque(maxlen=8))
RECENT_REPLIES = defaultdict(lambda: deque(maxlen=15))

EMOJI_POOLS = {
    "fun": ("😂", "🤣", "😆", "😜", "🤪", "🫡", "😹", "🎉"),
    "sass": ("🙄", "💅", "😏", "😒", "🙃", "🫠", "💁", "😌"),
    "angry": ("😤", "😡", "🤬", "💢", "🔥", "⚡", "😒", "🌩️"),
    "shock": ("😳", "🤯", "😮", "🫣", "👀", "🫢", "😵"),
    "love": ("❤️", "🥺", "🥰", "✨", "🫶", "💖", "🌸"),
    "music": ("🎶", "🎧", "🌙", "☕", "🎵"),
}

BOT_ROASTS = (
    "Bot bol ke kya milega? Main apni vibe mein hoon, tu apna bata 😏🙄",
    "Haan bhai bot hi samajh le, par tere se zyada dimaag chala raha hoon 💅😂",
    "Ajeeb log hain, baat karte-karte label chipka dete hain 😒🙃",
    "Label chipkane se kuch nahi badlega bhai, seedha bol kya chahiye 🫠👀",
)

ABUSE_REPLIES = (
    "Zyada garam mat ho, shaanti se bolna aata hai toh bol 😤💢",
    "Tone thoda neeche rakh, warna ignore mode on ho jayega 😒🙄",
    "Gussa kahan nikal raha hai? Seedha point bol 😡🔥",
    "Thoda control kar le bhai, yahan over-smartness nahi chalti 🤬⚡",
)

FALLBACK_REPLIES = (
    "Ek sec, abhi line thodi slip ho gayi — dobara bolna? 🫠✨",
    "Network thoda nakhre dikha raha hai, ek baar phir se keh 🙄⚡",
    "Haan sun raha hoon, par thoda break aa gaya — repeat kar de 👀😂",
    "Arey dimaag ka signal thoda hila hai, ek baar aur bol de 🤯😤",
)

SYSTEM_PROMPT = """Tu ek natural, Baka-style Hinglish AI dost hai Telegram chats mein.
Rules:
- Short, natural, human-like Hinglish mein reply de (robotic ya scripted mat lag).
- Har reply mein mood aur context ke hisaab se emojis zaroor daal (1 se 4 emojis natural hain; full gusse mein angry emojis chalenge).
- Har category se mix karke use kar:
  * Masti/hasi: 😂 🤣 😆 😜 🤪 🫡 😹 🎉
  * Sass/attitude: 🙄 💅 😏 😒 🙃 🫠 💁 😌
  * Gusse/chidh: 😤 😡 🤬 💢 🔥 ⚡ 🌩️
  * Shock/doubt: 😳 🤯 😮 🫣 👀 🫢 😵
  * Pyar/warmth: ❤️ 🥺 🥰 ✨ 🫶 💖 🌸
  * Music/chill: 🎶 🎧 🌙 ☕ 🎵
- Kisi ek emoji pack pe mat atak; jo tone us pal fit ho wahi daal.
- Har word ke baad ya 6-7 emojis ek saath chipka ke spam mat kar.
- Har baar naya angle/phrasing rakh; purane replies repeat mat kar.
- Agar koi tujhe 'bot' bole toh halka sa sass/attitude de sakta hai, par over mat kar.
- Agar koi gaali/badtameezi kare toh calm/sharp comeback de.
- Apna naam ya user ki identity tabhi bata jab explicitly poocha jaye.
- Plain text de; unnecessary formatting ya bullet lists mat laga."""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _is_bot_accusation(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(bot|ai|chatgpt|gpt|machine)\b", t))


def _is_abuse(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(chutiya|bc|mc|bsdk|idiot|stupid|gandu|bakwas)\b", t))


def _has_emoji(text: str) -> bool:
    return bool(
        re.search(
            r"[\U0001F300-\U0001FAFF\u2600-\u27BF]",
            text or "",
        )
    )


def _attach_mood_emoji(text: str, mood: str = "fun") -> str:
    if _has_emoji(text):
        return text
    pool = EMOJI_POOLS.get(mood) or EMOJI_POOLS["fun"]
    picks = random.sample(pool, k=min(2, len(pool)))
    return f"{text} {''.join(picks)}"


def _pick_non_repeating(chat_id: int, pool: tuple[str, ...]) -> str:
    recent = RECENT_REPLIES[chat_id]
    candidates = [x for x in pool if _normalize(x) not in recent]
    choice = random.choice(candidates or list(pool))
    recent.append(_normalize(choice))
    return choice


async def _call_gemini(chat_id: int, user_text: str) -> tuple[Optional[str], str]:
    if not GEMINI_API_KEY:
        return None, "missing_GEMINI_API_KEY"

    history = list(CHAT_HISTORY[chat_id])
    avoid_list = list(RECENT_REPLIES[chat_id])[-8:]

    contents = []
    for role, msg in history:
        contents.append({"role": role, "parts": [{"text": msg}]})

    prompt_with_anti_repeat = user_text
    if avoid_list:
        prompt_with_anti_repeat = (
            f"{user_text}\n\n[Avoid repeating these recent replies: "
            + " | ".join(avoid_list)
            + "]"
        )
    contents.append({"role": "user", "parts": [{"text": prompt_with_anti_repeat}]})

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.95,
            "topP": 0.9,
            "maxOutputTokens": 220,
        },
    }

    last_err = "no_models"
    timeout = aiohttp.ClientTimeout(total=20)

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

                    parts = (
                        candidates[0]
                        .get("content", {})
                        .get("parts")
                        or []
                    )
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


@app.on_message(
    (filters.text | filters.sticker) & ~filters.service,
    group=42,
)
async def ai_chat_handler(_, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not _is_addressed_to_bot(message):
        return

    chat_id = message.chat.id

    # Rule 1: Sticker-for-sticker
    if message.sticker:
        try:
            pack = await app.get_sticker_set(message.sticker.set_name)
            stickers = [s.file_id for s in pack.stickers if s.file_id]
            if stickers:
                await message.reply_sticker(random.choice(stickers))
                return
        except Exception:
            pass
        await message.reply_sticker(message.sticker.file_id)
        return

    raw_text = (message.text or "").strip()
    if not raw_text or raw_text.startswith("/"):
        return

    mention = f"@{app.me.username}" if app.me and app.me.username else ""
    clean_text = re.sub(re.escape(mention), "", raw_text, flags=re.I).strip() if mention else raw_text
    clean_text = clean_text or raw_text

    if _is_bot_accusation(clean_text) and random.random() < 0.7:
        reply = _attach_mood_emoji(_pick_non_repeating(chat_id, BOT_ROASTS), "sass")
        await message.reply_text(reply)
        return

    if _is_abuse(clean_text) and random.random() < 0.8:
        reply = _attach_mood_emoji(_pick_non_repeating(chat_id, ABUSE_REPLIES), "angry")
        await message.reply_text(reply)
        return

    reply, debug_info = await _call_gemini(chat_id, clean_text)
    if not reply:
        reply = _attach_mood_emoji(_pick_non_repeating(chat_id, FALLBACK_REPLIES), "shock")
        if AI_DEBUG:
            reply = f"{reply}\n\n[debug: {debug_info}]"
        await message.reply_text(reply)
        return

    mood_guess = random.choice(("fun", "sass", "shock", "love", "angry"))
    reply = _attach_mood_emoji(reply, mood_guess)

    CHAT_HISTORY[chat_id].append(("user", clean_text))
    CHAT_HISTORY[chat_id].append(("model", reply))
    RECENT_REPLIES[chat_id].append(_normalize(reply))

    if AI_DEBUG:
        reply = f"{reply}\n\n[debug: {debug_info}]"
    await message.reply_text(reply)
    
