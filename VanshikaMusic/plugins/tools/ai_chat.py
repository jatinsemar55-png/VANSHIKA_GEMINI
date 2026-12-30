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
GEMINI_MODEL = "gemini-2.5-flash"

# अपने stickers के file_id यहाँ डालो (same sticker echo नहीं होगा)
STICKER_IDS = [
    # "CAACAgIAAxkBAA...",
]

REACTIONS = ["❤", "🔥", "😂", "✨"]
REACTION_CHANCE = 0.08          # बहुत कम — मुश्किल से कभी-कभार
REACTION_COOLDOWN_SEC = 60      # 1 मिनट में 1 से ज़्यादा reaction नहीं
AUTO_STICKER_CHANCE = 0.12      # बीच-बीच में कभी-कभार sticker
TYPING_DELAY_RANGE = (0.9, 1.8)

# Chat memory (topic समझने के लिए)
_chat_history: dict[int, deque] = defaultdict(lambda: deque(maxlen=8))
_last_reaction_at: dict[int, float] = {}

IGNORED_COMMANDS = [
    "start",
    "help",
    "ping",
    "play",
    "vplay",
    "stream",
    "pause",
    "resume",
    "skip",
    "stop",
    "end",
    "queue",
    "reload",
    "admincache",
    "tagall",
    "all",
    "cancel",
]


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
    lines = [f"{role}: {text}" for role, text in items]
    return "\n".join(lines)


async def _call_gemini(parts: list) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        import aiohttp

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{GEMINI_MODEL}:generateContent?key={api_key}"
        )
        payload = {"contents": [{"parts": parts}]}
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    return None
                resp_parts = (
                    candidates[0].get("content", {}).get("parts") or []
                )
                text = "".join(p.get("text", "") for p in resp_parts).strip()
                return text or None
    except Exception:
        return None


async def generate_ai_reply(client, message: Message) -> str:
    chat_id = message.chat.id
    history = _build_history_text(chat_id)

    base_instruction = (
        "Tum ek normal, natural Hinglish dost jaise baat karte ho. "
        "User ka naam ya @username baar-baar tag mat karo. "
        "Over-the-top emojis mat lagao. Pichli chat ka context samajh kar "
        "seedha, short aur relatable jawab do."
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
                b64_data = base64.b64encode(raw).decode("utf-8")
                prompt = (
                    f"{base_instruction}\n"
                    f"Context:\n{history}\n"
                    "Voice/video ki baat sun kar natural reply do."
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
        return "Awaaz thodi clear nahi aayi, ek baar phir bolna?"

    if message.sticker:
        prompt = (
            f"{base_instruction}\n"
            f"Context:\n{history}\n"
            "User ne sticker bheja hai. Bas ek normal, short reaction-style line do."
        )
        gem_text = await _call_gemini([{"text": prompt}])
        reply = gem_text or "Haha sahi hai"
        _chat_history[chat_id].append(("User", "[sticker]"))
        _chat_history[chat_id].append(("Bot", reply))
        return reply

    user_text = (message.text or message.caption or "").strip()
    if user_text:
        prompt = (
            f"{base_instruction}\n"
            f"Recent chat:\n{history}\n"
            f"Abhi ka message: {user_text}"
        )
        gem_text = await _call_gemini([{"text": prompt}])
        if gem_text:
            _chat_history[chat_id].append(("User", user_text))
            _chat_history[chat_id].append(("Bot", gem_text))
            return gem_text

    return "Haan bol, sun raha hoon."


async def send_human_ai_reply(client, message: Message, reply_text: str):
    chat_id = message.chat.id
    loop = asyncio.get_running_loop()
    now = loop.time()

    # Reaction: बहुत कम और cooldown के साथ
    last_rx = _last_reaction_at.get(chat_id, 0)
    if (now - last_rx) >= REACTION_COOLDOWN_SEC and random.random() < REACTION_CHANCE:
        try:
            await client.send_reaction(
                chat_id=chat_id,
                message_id=message.id,
                emoji=random.choice(REACTIONS),
            )
            _last_reaction_at[chat_id] = now
        except Exception:
            pass

    # Typing indicator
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

    # हमेशा सीधे मैसेज पर reply
    try:
        await client.send_message(
            chat_id=chat_id,
            text=reply_text,
            reply_to_message_id=message.id,
        )
    except Exception:
        await message.reply_text(reply_text, quote=True)

    # बीच-बीच में कभी-कभार अपने pack से sticker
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
    
