import asyncio
import base64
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

# अपने stickers के file_id यहाँ डालो (ताकि यूज़र का same sticker कभी repeat न हो)
STICKER_IDS = [
    # "CAACAgIAAxkBAA...",
    # "CAACAgIAAxkBAA...",
]

REACTIONS = ["❤", "🔥", "😂", "👍", "✨", "🥰"]

REACTION_CHANCE = 0.35          # 35% मैसेज पर reaction
AUTO_STICKER_CHANCE = 0.18      # 18% चांस पर reply के बाद random sticker
TYPING_DELAY_RANGE = (1.0, 2.2)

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
    user_name = message.from_user.first_name if message.from_user else "Dost"
    system_prompt = (
        "Tum ek friendly Hinglish Telegram AI bot ho (Gemini Music). "
        "Short, natural aur mast reply do. Agar audio/voice/video mila hai to "
        "uski baat sun kar seedha uska jawab do."
    )

    # 1. Voice note / Video note / Audio / Video की आवाज़ सुनकर जवाब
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
                gem_text = await _call_gemini(
                    [
                        {
                            "text": (
                                f"{system_prompt}\n"
                                f"User ({user_name}) ne voice/video bheja hai. "
                                "Iski awaaz sun kar reply do."
                            )
                        },
                        {
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": b64_data,
                            }
                        },
                    ]
                )
                if gem_text:
                    return gem_text
        except Exception:
            pass

        return random.choice(
            [
                f"Awaaz thodi clear nahi aayi {user_name}, ek baar phir bolna?",
                "Mast voice tha! Par abhi audio sunne mein thoda issue aa raha hai.",
            ]
        )

    # 2. Sticker आने पर (same sticker echo नहीं)
    if message.sticker:
        gem_text = await _call_gemini(
            [
                {
                    "text": (
                        f"{system_prompt}\n"
                        f"User ({user_name}) ne ek sticker bheja hai. "
                        "Ek chhota, funny/friendly reply do."
                    )
                }
            ]
        )
        return gem_text or random.choice(
            [
                f"Haha mast sticker tha {user_name}! 😄",
                "Yeh wala sticker kaafi sahi laga ✨",
                "Bata aaj kya scene hai?",
            ]
        )

    # 3. Text / Caption
    user_text = (message.text or message.caption or "").strip()
    if user_text:
        gem_text = await _call_gemini(
            [
                {
                    "text": (
                        f"{system_prompt}\n"
                        f"User ({user_name}) ne kaha: {user_text}"
                    )
                }
            ]
        )
        if gem_text:
            return gem_text

    return random.choice(
        [
            f"Haan {user_name}, sun raha hoon! Bata kya chal raha hai?",
            "Mast! Aur sunao aaj ka kya plan hai?",
            "Bilkul, main yahin hoon — bol kya baat karni hai?",
        ]
    )


async def send_human_ai_reply(client, message: Message, reply_text: str):
    chat_id = message.chat.id

    # Random reaction
    if random.random() < REACTION_CHANCE:
        try:
            await client.send_reaction(
                chat_id=chat_id,
                message_id=message.id,
                emoji=random.choice(REACTIONS),
            )
        except Exception:
            pass

    # Typing indicator + guaranteed reply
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
        await message.reply_text(reply_text, quote=True)
    except Exception:
        await client.send_message(chat_id, reply_text)

    # चैट के बीच कभी-कभी अपने pack से random sticker
    if STICKER_IDS and random.random() < AUTO_STICKER_CHANCE:
        try:
            await asyncio.sleep(random.uniform(0.6, 1.4))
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
    ) or any(k in text_lower for k in ("gemini", "ai ", "hi ai", "hey ai"))

    if not (
        is_private
        or is_reply_to_bot
        or is_mentioned
        or message.sticker
        or message.voice
        or message.video_note
    ):
        return

    reply_text = await generate_ai_reply(client, message)
    await send_human_ai_reply(client, message, reply_text)
    
