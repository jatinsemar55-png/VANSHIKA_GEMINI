import asyncio
import base64
from collections import defaultdict, deque
import os
import random
from pyrogram import filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message

from config import BANNED_USERS
from VanshikaMusic import app

# ==========================================
# SETTINGS
# ==========================================
AI_CHAT_ENABLED = True
GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
]

STICKER_IDS = [
    # "CAACAgIAAxkBAA...",
]

REACTIONS = ["❤", "🔥", "😂", "✨"]
REACTION_CHANCE = 0.20          # 20% मैसेज पर reaction
REACTION_COOLDOWN_SEC = 25
AUTO_STICKER_CHANCE = 0.15
TYPING_DELAY_RANGE = (0.8, 1.6)

_chat_history: dict[int, deque] = defaultdict(lambda: deque(maxlen=10))
_last_reaction_at: dict[int, float] = {}

IGNORED_COMMANDS = [
    "start", "help", "ping", "play", "vplay", "stream",
    "pause", "resume", "skip", "stop", "end", "queue",
    "reload", "admincache", "tagall", "all", "cancel",
]


def _get_api_key() -> str:
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_KEY"):
        val = os.getenv(name, "").strip()
        if val:
            return val
    return ""


async def _get_bot_info(client):
    me = getattr(client, "me", None)
    if me is None:
        me = await client.get_me()
        client.me = me
    return me


def _build_history_text(chat_id: int) -> str:
    items = list(_chat_history[chat_id])
    if not items:
        return ""
    return "\n".join(f"{role}: {text}" for role, text in items)


def _smart_fallback(user_text: str, is_voice: bool = False) -> str:
    t = (user_text or "").lower()
    if is_voice:
        return random.choice([
            "Voice sun liya ✨ par abhi clear samajh nahi aaya, ek baar text mein bata de?",
            "Awaaz aayi thi 🎧 thoda network/API issue chal raha hai, kya bola tha?",
        ])
    if any(w in t for w in ("kya kar", "kya kr", "doing", "wyd")):
        return random.choice([
            "Bas yahin chat aur VC sambhal raha hoon ✨ tu bata kya scene hai?",
            "Chill kar raha hoon 😎 tum sunao kya chal raha hai?",
        ])
    if any(w in t for w in ("kaise ho", "kaisi ho", "how are", "haal")):
        return random.choice([
            "Ekdam mast hoon 🔥 tu bata kaisa hai?",
            "Badhiya yaar ✨ aaj ka din kaisa ja raha?",
        ])
    if any(w in t for w in ("hi", "hello", "hey", "hii")):
        return random.choice([
            "Haan ji ✨ bolo kya baat hai?",
            "Heyy 😊 sun raha hoon, bata?",
        ])
    return random.choice([
        "Sahi baat hai ✨ aur bata aage kya?",
        "Hmm samajh gaya 😄 ispe tera kya plan hai?",
        "Mast bola 🔥 thoda aur detail mein bata?",
    ])


async def _call_gemini(parts: list) -> str | None:
    api_key = _get_api_key()
    if not api_key:
        return None
    try:
        import aiohttp

        timeout = aiohttp.ClientTimeout(total=25)
        payload = {"contents": [{"parts": parts}]}
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for model in GEMINI_MODELS:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent?key={api_key}"
                )
                async with session.post(url, json=payload) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        continue
                    resp_parts = (
                        candidates[0].get("content", {}).get("parts") or []
                    )
                    text = "".join(p.get("text", "") for p in resp_parts).strip()
                    if text:
                        return text
    except Exception:
        return None
    return None


async def generate_ai_reply(client, message: Message) -> str:
    chat_id = message.chat.id
    history = _build_history_text(chat_id)

    base_instruction = (
        "Tum ek friendly, natural Hinglish dost ho (Gemini Music). "
        "Seedha reply do, baar-baar @username mat likho, aur reply mein "
        "1-2 natural emojis bhi use karo. Context ke hisaab se jawab do."
    )

    media_obj = (
        message.voice
        or message.video_note
        or message.audio
        or message.video
    )
    if media_obj:
        mime_type = getattr(media_obj, "mime_type", None) or (
            "audio/ogg" if message.voice else "video/mp4"
        )
        try:
            media_bytes = await client.download_media(message, in_memory=True)
            if media_bytes:
                raw = (
                    media_bytes.getvalue()
                    if hasattr(media_bytes, "getvalue")
                    else bytes(media_bytes)
                )
                if raw:
                    b64_data = base64.b64encode(raw).decode("utf-8")
                    prompt = (
                        f"{base_instruction}\n"
                        f"Context:\n{history}\n"
                        "Is voice/video ki baat sun kar natural reply do."
                    )
                    gem_text = await _call_gemini(
                        [
                            {"text": prompt},
                            {
                                "inline_data": {
                                    "mime_type": mime_type,
                                    "data": b64_data,
                                }
                            },
                        ]
                    )
                    if gem_text:
                        _chat_history[chat_id].append(("User", "[voice/video]"))
                        _chat_history[chat_id].append(("Bot", gem_text))
                        return gem_text
        except Exception:
            pass

        reply = _smart_fallback("", is_voice=True)
        _chat_history[chat_id].append(("User", "[voice/video]"))
        _chat_history[chat_id].append(("Bot", reply))
        return reply

    if message.sticker:
        prompt = (
            f"{base_instruction}\n"
            f"Context:\n{history}\n"
            "User ne sticker bheja hai. Short, funny Hinglish reply do."
        )
        gem_text = await _call_gemini([{"text": prompt}])
        reply = gem_text or random.choice([
            "Haha mast sticker tha 😂",
            "Yeh wala sahi laga ✨",
        ])
        _chat_history[chat_id].append(("User", "[sticker]"))
        _chat_history[chat_id].append(("Bot", reply))
        return reply

    user_text = (message.text or message.caption or "").strip()
    if user_text:
        prompt = (
            f"{base_instruction}\n"
            f"Recent chat:\n{history}\n"
            f"Message: {user_text}"
        )
        gem_text = await _call_gemini([{"text": prompt}])
        reply = gem_text or _smart_fallback(user_text, is_voice=False)
        _chat_history[chat_id].append(("User", user_text))
        _chat_history[chat_id].append(("Bot", reply))
        return reply

    return _smart_fallback("", is_voice=False)


async def _try_react(client, chat_id: int, message_id: int):
    loop = asyncio.get_running_loop()
    now = loop.time()
    if (now - _last_reaction_at.get(chat_id, 0)) < REACTION_COOLDOWN_SEC:
        return
    if random.random() >= REACTION_CHANCE:
        return

    emoji = random.choice(REACTIONS)
    try:
        if hasattr(client, "send_reaction"):
            await client.send_reaction(chat_id, message_id, emoji)
            _last_reaction_at[chat_id] = now
    except Exception:
        pass


async def send_human_ai_reply(client, message: Message, reply_text: str):
    chat_id = message.chat.id

    await _try_react(client, chat_id, message.id)

    action = (
        ChatAction.RECORD_AUDIO
        if (message.voice or message.audio)
        else ChatAction.TYPING
    )
    try:
        await client.send_chat_action(chat_id, action)
        await asyncio.sleep(random.uniform(*TYPING_DELAY_RANGE))
    except Exception:
        pass

    try:
        await client.send_message(
            chat_id=chat_id,
            text=reply_text,
            reply_to_message_id=message.id,
        )
    except Exception:
        await message.reply_text(reply_text, quote=True)

    if STICKER_IDS and random.random() < AUTO_STICKER_CHANCE:
        try:
            await asyncio.sleep(random.uniform(0.7, 1.5))
            await client.send_sticker(
                chat_id=chat_id,
                sticker=random.choice(STICKER_IDS),
            )
        except Exception:
            pass


@app.on_message(
    (
        filters.text
        | filters.sticker
        | filters.voice
        | filters.video_note
        | filters.audio
        | filters.video
    )
    & ~filters.command(IGNORED_COMMANDS)
    & ~BANNED_USERS
)
async def ai_chat_handler(client, message: Message):
    if not AI_CHAT_ENABLED:
        return
    if not message.from_user or message.from_user.is_bot:
        return

    me = await _get_bot_info(client)
    is_private = message.chat.type == ChatType.PRIVATE
    is_reply_to_bot = bool(
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.id == me.id
    )
    text_lower = (message.text or "").lower()
    is_mentioned = bool(
        me.username and f"@{me.username.lower()}" in text_lower
    )

    if not (
        is_private
        or is_reply_to_bot
        or is_mentioned
        or message.voice
        or message.video_note
    ):
        return

    reply_text = await generate_ai_reply(client, message)
    await send_human_ai_reply(client, message, reply_text)
