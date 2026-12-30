import asyncio
import os
import random
from pyrogram import filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message

from config import BANNED_USERS
from VanshikaMusic import app

# ==========================================
# SETTINGS (यहाँ अपने हिसाब से बदल सकते हो)
# ==========================================
AI_CHAT_ENABLED = True

# अपने चुने हुए stickers के file_id यहाँ डालो (ताकि यूज़र का same sticker echo न हो)
STICKER_IDS = [
    # "CAACAgIAAxkBAA...",
    # "CAACAgIAAxkBAA...",
]

REACTIONS = ["❤", "🔥", "😂", "👍", "✨", "🥰"]

REACTION_CHANCE = 0.35      # 35% मैसेज पर reaction
AUTO_STICKER_CHANCE = 0.18  # 18% चांस पर बातचीत के बीच sticker
TYPING_DELAY_RANGE = (1.2, 2.5)


# ==========================================
# AI REPLY GENERATOR (अपना API/LLM यहाँ जोड़ो)
# ==========================================
async def generate_ai_reply(message: Message) -> str:
    """
    अगर तुम्हारे repo में पहले से कोई AI function है (जैसे ask_gemini / get_ai_response),
    तो उसे यहाँ call कर दो।
    """
    user_text = (message.text or message.caption or "").strip()
    user_name = message.from_user.first_name if message.from_user else "Dost"

    # Optional: अगर env में GEMINI_API_KEY सेट है तो सीधे Gemini REST API से जवाब लेगा
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key and user_text:
        try:
            import aiohttp

            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.5-flash:generateContent?key={api_key}"
            )
            payload = {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "Tum ek friendly Hinglish Telegram AI bot ho (Gemini Music). "
                                    "Short, natural aur mast reply do. "
                                    f"User ({user_name}) ne kaha: {user_text}"
                                )
                            }
                        ]
                    }
                ]
            }
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=20) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        candidates = data.get("candidates") or []
                        if candidates:
                            parts = (
                                candidates[0]
                                .get("content", {})
                                .get("parts")
                                or []
                            )
                            text = "".join(p.get("text", "") for p in parts).strip()
                            if text:
                                return text
        except Exception:
            pass

    # Fallback (अगर API key नहीं है या sticker आया है)
    if message.sticker:
        return random.choice(
            [
                f"Haha mast sticker tha {user_name}! 😄",
                "Yeh wala sticker kaafi sahi laga ✨",
                "Bata aaj kya scene hai?",
            ]
        )

    return random.choice(
        [
            f"Haan {user_name}, sun raha hoon! Bata kya chal raha hai?",
            "Mast! Aur sunao aaj ka kya plan hai?",
            "Bilkul, main yahin hoon — bol kya baat karni hai?",
        ]
    )


# ==========================================
# HUMAN-LIKE DELIVERY (Reaction + Typing + Reply + Sticker)
# ==========================================
async def send_human_ai_reply(client, message: Message, reply_text: str):
    chat_id = message.chat.id

    # 1. कभी-कभार मैसेज पर reaction
    if random.random() < REACTION_CHANCE:
        try:
            await client.send_reaction(
                chat_id=chat_id,
                message_id=message.id,
                emoji=random.choice(REACTIONS),
            )
        except Exception:
            pass

    # 2. ऊपर "typing..." indicator दिखाओ
    try:
        await client.send_chat_action(chat_id, ChatAction.TYPING)
        await asyncio.sleep(random.uniform(*TYPING_DELAY_RANGE))
    except Exception:
        pass

    # 3. Main AI reply
    await message.reply_text(reply_text, quote=True)

    # 4. कभी-कभार अपने pack से random sticker (same sticker echo नहीं)
    if STICKER_IDS and random.random() < AUTO_STICKER_CHANCE:
        try:
            await asyncio.sleep(random.uniform(0.6, 1.4))
            await client.send_sticker(
                chat_id=chat_id,
                sticker=random.choice(STICKER_IDS),
            )
        except Exception:
            pass


# ==========================================
# HANDLERS (Private + Group reply/mention + Sticker)
# ==========================================
@app.on_message(
    (filters.text | filters.sticker)
    & ~filters.command(
        [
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
    )
    & ~BANNED_USERS
)
async def ai_chat_handler(client, message: Message):
    if not AI_CHAT_ENABLED:
        return
    if not message.from_user or message.from_user.is_bot:
        return

    is_private = message.chat.type == ChatType.PRIVATE
    is_reply_to_bot = bool(
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.id == client.me.id
    )
    text_lower = (message.text or "").lower()
    is_mentioned = bool(
        client.me.username and f"@{client.me.username.lower()}" in text_lower
    ) or any(k in text_lower for k in ("gemini", "ai ", "hi ai", "hey ai"))

    # Group में सिर्फ़ reply, mention या sticker पर जवाब दे (ताकि हर message में न कूदे)
    if not (is_private or is_reply_to_bot or is_mentioned or message.sticker):
        return

    # Sticker आने पर कभी-कभी सिर्फ़ reaction/sticker से भी respond कर सकता है
    if message.sticker and not is_private and random.random() < 0.5:
        if STICKER_IDS:
            try:
                await client.send_chat_action(message.chat.id, ChatAction.TYPING)
                await asyncio.sleep(random.uniform(0.7, 1.5))
                await client.send_sticker(
                    chat_id=message.chat.id,
                    sticker=random.choice(STICKER_IDS),
                )
            except Exception:
                pass
        return

    reply_text = await generate_ai_reply(message)
    await send_human_ai_reply(client, message, reply_text)
