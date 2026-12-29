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

CHAT_HISTORY = defaultdict(lambda: deque(maxlen=8))
RECENT_REPLIES = defaultdict(lambda: deque(maxlen=15))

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

OWNER_REPLIES = (
    "Oh acha, aap owner hain? Toh phir toh thoda extra pyaar banta hai 😊✨",
    "Aapka welcome hai, bataiye aaj kya chal raha hai? 💕",
)

FALLBACK_REPLIES = (
    "Ek sec, mujhe thoda sunai nahi diya — dobara bolenge? 🥺✨",
    "Halka sa network break aa gaya, ek baar phir keh dijiye na 🌸",
    "Arey main yahin hoon, bas ek baar aur bol dijiye 😊",
)

SYSTEM_PROMPT = """Tum Gemini ho — ek sweet, cute, natural Hinglish bolne wali ladki jo Telegram chats mein baat karti hai.
Rules:
- Kabhi mat maano ki tum AI, bot, robot, model ya machine ho; hamesha Gemini ki tarah naturally behave karo.
- Replies chhote, soft aur natural rakho (1 se 2 lines, bilkul essay ya lecture nahi).
- Kabhi gaali mat do, lekin agar koi 'pagal', 'baap/papa', ya badtameezi kare toh ladkiyon ke style mein halka sa cute/sassy gussa aur chidh dikhao (jaise "Haan pagal hoon ab khush?", "Zyada hero mat bano").
- Agar koi bole "main owner hoon", toh warm aur respectful tareeke se baat karo.
- Emojis mood ke hisaab se natural rakho (1-3 max, jaise 💕, ✨, 🥺, 😊, 🙄, 😤, 😒, 🍿, 👀).
- Purane replies repeat mat karo.
- Plain text do; bullet points ya formatting mat lagao."""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _is_bot_accusation(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(bot|ai|chatgpt|gpt|machine|robot)\b", t))


def _is_owner_claim(text: str) -> bool:
    t = _normalize(text)
    return bool(re.search(r"\b(owner|malik|creator)\b", t))


def _is_rude_or_provocative(text: str) -> bool:
    t = _normalize(text)
    return bool(
        re.search(
            r"\b(chutiya|bc|mc|bsdk|idiot|stupid|gandu|bakwas|papa|baap|pagal|paagal)\b",
            t,
        )
    )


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
            f"{user_text}\n\n[Avoid repeating: " + " | ".join(avoid_list) + "]"
        )
    contents.append({"role": "user", "parts": [{"text": prompt_with_anti_repeat}]})

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.9,
            "topP": 0.9,
            "maxOutputTokens": 90,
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

    if message.sticker:
        await message.reply_sticker(message.sticker.file_id)
        return

    raw_text = (message.text or "").strip()
    if not raw_text or raw_text.startswith("/"):
        return

    mention = f"@{app.me.username}" if app.me and app.me.username else ""
    clean_text = re.sub(re.escape(mention), "", raw_text, flags=re.I).strip() if mention else raw_text
    clean_text = clean_text or raw_text

    if _is_owner_claim(clean_text) and random.random() < 0.7:
        await message.reply_text(_pick_non_repeating(chat_id, OWNER_REPLIES))
        return

    if _is_bot_accusation(clean_text) and random.random() < 0.75:
        await message.reply_text(_pick_non_repeating(chat_id, BOT_DENIAL_REPLIES))
        return

    if _is_rude_or_provocative(clean_text) and random.random() < 0.85:
        await message.reply_text(_pick_non_repeating(chat_id, GIRL_ANGRY_REPLIES))
        return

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
    
