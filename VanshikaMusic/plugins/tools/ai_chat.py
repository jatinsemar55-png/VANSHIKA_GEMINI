import os
import random
from pyrogram import filters
from pyrogram.enums import ChatType
from pyrogram.types import Message

from VanshikaMusic import app
from config import BANNED_USERS

try:
    from config import GEMINI_API_KEY as _CONFIG_GEMINI_KEY
except Exception:
    _CONFIG_GEMINI_KEY = ""

try:
    import aiohttp
except Exception:
    aiohttp = None

CHAT_HISTORY: dict[tuple[int, int], list[dict]] = {}

SYSTEM_PROMPT = (
    "Tum Gemini jaisa helpful, calm, friendly aur respectful Telegram AI assistant ho. "
    "Har sawaal aur baat ka seedha, natural Hinglish mein jawab do. "
    "Kabhi gaali mat do, rude mat bano, aur zaroorat se zyada lamba mat likho."
)

HINGLISH_FALLBACKS = {
    "hello": ["Hello! Kaise hain aap?", "Hello, bataiye aaj kya chal raha hai?"],
    "hi": ["Hi! Sab badhiya?", "Hi, kya haal hain?"],
    "kaisi ho": ["Badhiya hoon, aap kya kar rahe ho?", "Mast hoon! Aap sunao?"],
    "kya kar rahi ho": ["Bas group sambhal rahi hoon. Aap bataiye?", "Aapke sawaalon ka wait kar rahi thi!"],
    "bye": ["Bye, dhyaan rakhna!", "Okay, phir milte hain!"],
}

DEFAULT_FALLBACKS = [
    "Haan, sun rahi hoon! Aur bataiye?",
    "Achha, bilkul sahi.",
    "Hmm, kya plan hai aaj ka?",
]


def _get_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or _CONFIG_GEMINI_KEY or "").strip()


def _fallback_reply(text: str) -> str:
    t = (text or "").lower().strip()
    for key, replies in HINGLISH_FALLBACKS.items():
        if key in t:
            return random.choice(replies)
    return random.choice(DEFAULT_FALLBACKS)


async def _ask_gemini(chat_id: int, user_id: int, prompt: str) -> str | None:
    api_key = _get_api_key()
    if not api_key or aiohttp is None:
        return None

    key = (chat_id, user_id)
    history = CHAT_HISTORY.get(key, [])

    contents = list(history)
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.8,
            "maxOutputTokens": 220,
        },
    }

    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            return None
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        reply = "".join(p.get("text", "") for p in parts).strip()
        if not reply:
            return None

        history.append({"role": "user", "parts": [{"text": prompt}]})
        history.append({"role": "model", "parts": [{"text": reply}]})
        CHAT_HISTORY[key] = history[-10:]
        return reply
    except Exception:
        return None


async def _is_bot_addressed(client, message: Message) -> bool:
    if not message.chat:
        return False

    # 1. DM (Private chat)
    if message.chat.type == ChatType.PRIVATE:
        return True

    me = getattr(client, "me", None)
    if me is None:
        try:
            me = await client.get_me()
            client.me = me
        except Exception:
            me = None

    bot_id = getattr(me, "id", None)
    username = (getattr(me, "username", None) or "").lower()

    # 2. Bot ke message ka reply
    rep = message.reply_to_message
    if rep and rep.from_user and bot_id and rep.from_user.id == bot_id:
        return True

    # 3. Bot ka @username tag
    text = (message.text or message.caption or "").lower()
    if username and f"@{username}" in text:
        return True

    return False


@app.on_message(filters.command("clear", prefixes=["/", "."]) & ~BANNED_USERS)
async def clear_chat_memory(client, message: Message):
    if not message.from_user:
        return
    CHAT_HISTORY.pop((message.chat.id, message.from_user.id), None)
    await message.reply_text("Chat memory clear kar di hai.")


@app.on_message(filters.text & ~filters.command([]) & ~BANNED_USERS)
async def ai_chat_handler(client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not await _is_bot_addressed(client, message):
        return

    raw_text = (message.text or message.caption or "").strip()
    me = getattr(client, "me", None)
    if me and getattr(me, "username", None):
        raw_text = raw_text.replace(f"@{me.username}", "").replace(f"@{me.username.lower()}", "").strip()
    if not raw_text:
        raw_text = "hello"

    reply = await _ask_gemini(message.chat.id, message.from_user.id, raw_text)
    if not reply:
        reply = _fallback_reply(raw_text)

    await message.reply_text(reply)
