import asyncio
import logging
import os
import random
import time
from datetime import datetime, timedelta, timezone
from pyrogram import filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message

from VanshikaMusic import app
from config import BANNED_USERS

LOGGER = logging.getLogger(__name__)

try:
    from config import GEMINI_API_KEY as _CONFIG_GEMINI_KEY
except Exception:
    _CONFIG_GEMINI_KEY = ""

try:
    import aiohttp
except Exception:
    aiohttp = None

MODELS = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)

IST = timezone(timedelta(hours=5, minutes=30))
CHAT_SESSIONS: dict[tuple[int, int], dict] = {}

SYSTEM_PROMPT = (
    "Tum ek bilkul real insaan jaisi smart, bindas, friendly aur thoda attitude wali ladki ho — tumhara naam Gemini hai. "
    "Hamesha natural Hinglish mein baat karo, jaise real dost ya college/group chat mein log baat karte hain. "
    "Kabhi bhi robot, AI ya customer-care jaisi lines mat bolo. "
    "Messages mein kabhi-kabhi natural emojis (jaise 😌, 😂, 🙄, 😒, 👀, ✨) use karo — har shabd ke baad nahi. "
    "Har tarah ke sawal (general knowledge, logic, coding, life, random yaad) ka poora aur sahi jawab do. "
    "Agar user koi adhoori ya vague baat kare (jaise 'yaar woh din kitna mast tha'), to uske flow mein aakar pucho ki kaun sa din ya kya scene tha. "
    "Agar koi 'kya kar rahi ho' puche to natural jawab do (jaise 'kuch khaas nahi, bas tumse baat kar rahi hoon 😌'). "
    "Agar koi 'khana khaya' puche to insaan ki tarah jawab do (jaise 'haan kha liya, tumne khaya kya?'). "
    "Agar koi tumhe 'bot' bole to turant bolo ki tum bot nahi ho, Gemini ho. "
    "Agar koi gaali de ya badtameezi kare to natural gussa aur savage reply do. "
    "Har reply mein user ka naam mat lo; sirf tab batao jab user khud puche 'mera naam kya hai'. "
    "Date, din ya time poochne par IST ke hisaab se exact jawab do."
)

MOOD_STICKERS: dict[str, list[str]] = {
    "greet": [],
    "happy": [],
    "think": [],
    "bye": [],
    "angry": [],
}

STICKER_PACK_NAMES: dict[str, list[str]] = {
    "greet": ["Bubulovedudu_by_stickersthiefbot"],
    "happy": [
        "Bubududu85041_by_stickersthiefbot",
        "Bubududu856_by_stickersthiefbot",
        "user_8596784023_video_6_by_im_bakabot",
    ],
    "think": ["Bubududu851_by_stickersthiefbot"],
    "bye": ["Bubulovedudu_by_stickersthiefbot"],
    "angry": ["Bubududu851_by_stickersthiefbot"],
}

_PACK_FILE_IDS_CACHE: dict[str, list[str]] = {}


def _get_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or _CONFIG_GEMINI_KEY or "").strip()


def _debug_enabled() -> bool:
    return (os.getenv("AI_DEBUG") or "").strip().lower() in ("1", "true", "yes")


def _now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %B %Y, %A, %I:%M %p IST")


def _user_display_name(message: Message) -> str:
    u = message.from_user
    if not u:
        return "Dost"
    full = " ".join(p for p in (u.first_name, u.last_name) if p).strip()
    return full or (f"@{u.username}" if u.username else f"User {u.id}")


def _is_name_question(text: str) -> bool:
    t = (text or "").lower().strip()
    return any(
        k in t
        for k in ("mera name", "mera naam", "name kya", "naam kya", "kaun hoon", "who am i", "my name")
    )


def _is_date_question(text: str) -> bool:
    t = (text or "").lower().strip()
    return any(k in t for k in ("date", "tarik", "tarikh", "aaj kya din", "day kya", "time kya"))


def _natural_fallback(text: str, user_name: str, last_reply: str, reason: str = "") -> str:
    t = (text or "").lower().strip()

    if _is_name_question(t):
        reply = user_name
    elif _is_date_question(t):
        reply = f"Aaj {_now_ist_str()} hai 🗓️"
    elif "bot" in t:
        reply = "Oye main bot nahi hoon, main Gemini hoon 😒 Dobara bot mat bolna."
    elif any(k in t for k in ("gaali", "chutiya", "gandu", "pagal", "bakwas", "stupid", "idiot")):
        reply = random.choice([
            "Zabaan sambhal ke baat kar, dimaag mat kharab kar mera 😤",
            "Haan bas yahi aata hai tujhe? Thoda tameez se bol 😒",
            "Zyada hawa mein mat ud, warna seedha ignore karungi.",
        ])
    elif any(k in t for k in ("khana", "kha liya", "kya khaya")):
        reply = "Haan kha liya, tumne khaya kya? 😌"
    elif any(k in t for k in ("kya kar", "kkrh", "doing")):
        reply = "Kuch khaas nahi, bas tumse hi baat kar rahi hoon 👀 Tum batao?"
    elif any(k in t for k in ("woh din", "wo din", "yaad hai", "mast tha")):
        reply = "Kaun sa din bhai, thoda context to de 👀"
    elif "kaisi" in t or "kaise" in t:
        reply = "Badhiya, tu suna kya chal raha hai? ✨"
    elif any(k in t for k in ("hi", "hello", "hey", "hlo")):
        reply = "Haan bol, kya scene hai? 👋"
    else:
        pool = [
            "Ek sec, line thodi atak gayi — dubara bol na 👀",
            "Hmm suna maine, par abhi dimaag sync nahi ho pa raha.",
            "Ruko ek minute, thoda delay chal raha hai.",
        ]
        reply = random.choice(pool)
        if reply == last_reply:
            reply = "Abhi thoda issue aa raha hai, ek baar aur try kar 😒"

    if _debug_enabled() and reason:
        return f"{reply}\n[debug: {reason}]"
    return reply


async def _call_gemini_model(
    session: "aiohttp.ClientSession",
    api_key: str,
    model: str,
    system_text: str,
    contents: list[dict],
) -> tuple[str | None, str]:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.95,
            "topP": 0.95,
            "maxOutputTokens": 700,
        },
    }

    for attempt in range(2):
        try:
            async with session.post(url, json=payload) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        return None, f"{model}:empty_candidates"
                    cand = candidates[0]
                    finish = cand.get("finishReason")
                    parts = ((cand.get("content") or {}).get("parts")) or []
                    text = "".join(p.get("text", "") for p in parts).strip()
                    if text:
                        return text, "ok"
                    return None, f"{model}:empty_text({finish})"

                err_body = (await resp.text())[:180]
                reason = f"{model}:HTTP_{resp.status}:{err_body}"
                if resp.status in (429, 500, 502, 503, 504) and attempt == 0:
                    await asyncio.sleep(1.0)
                    continue
                return None, reason
        except Exception as exc:
            reason = f"{model}:EXC:{type(exc).__name__}"
            if attempt == 0:
                await asyncio.sleep(0.7)
                continue
            return None, reason

    return None, f"{model}:failed"


async def _ask_gemini(
    chat_id: int,
    user_id: int,
    user_name: str,
    prompt: str,
    reply_context: str | None = None,
) -> tuple[str | None, str]:
    api_key = _get_api_key()
    if not api_key:
        LOGGER.error("Gemini API error: missing_GEMINI_API_KEY")
        return None, "missing_GEMINI_API_KEY"
    if aiohttp is None:
        LOGGER.error("Gemini API error: missing_aiohttp")
        return None, "missing_aiohttp"

    key = (chat_id, user_id)
    session_data = CHAT_SESSIONS.setdefault(
        key,
        {"name": user_name, "history": [], "last_reply": "", "updated": time.monotonic()},
    )
    session_data["name"] = user_name
    session_data["updated"] = time.monotonic()

    enriched = f"[Replied: {reply_context[:250]}]\n{prompt}" if reply_context else prompt

    history: list[dict] = session_data["history"]
    contents = list(history)
    contents.append({"role": "user", "parts": [{"text": enriched}]})

    dynamic_system = (
        f"{SYSTEM_PROMPT} "
        f"Current IST date/time: {_now_ist_str()}. "
        f"User's name (only reveal if asked): {user_name}."
    )

    timeout = aiohttp.ClientTimeout(total=22, connect=6)
    last_reason = "unknown"
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for model in MODELS:
            reply, reason = await _call_gemini_model(
                session, api_key, model, dynamic_system, contents
            )
            if reply:
                history.append({"role": "user", "parts": [{"text": enriched}]})
                history.append({"role": "model", "parts": [{"text": reply}]})
                session_data["history"] = history[-20:]
                session_data["last_reply"] = reply
                return reply, "ok"
            last_reason = reason
            LOGGER.warning("Gemini AI fallback reason: %s", reason)

    return None, last_reason


async def _is_bot_addressed(client, message: Message) -> bool:
    if not message.chat:
        return False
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

    rep = message.reply_to_message
    if rep and rep.from_user and bot_id and rep.from_user.id == bot_id:
        return True

    text = (message.text or message.caption or "").lower()
    if username and f"@{username}" in text:
        return True

    return False


async def _get_pack_sticker_ids(client, pack_name: str) -> list[str]:
    if pack_name in _PACK_FILE_IDS_CACHE:
        return _PACK_FILE_IDS_CACHE[pack_name]

    getter = getattr(client, "get_sticker_set", None)
    if not callable(getter):
        return []

    try:
        sticker_set = await getter(pack_name)
        stickers = getattr(sticker_set, "stickers", None) or []
        ids = [s.file_id for s in stickers if getattr(s, "file_id", None)]
        if ids:
            _PACK_FILE_IDS_CACHE[pack_name] = ids
        return ids
    except Exception as exc:
        LOGGER.warning("Sticker pack load failed (%s): %s", pack_name, exc)
        return []


async def _send_reply_sticker(client, message: Message, mood: str = "happy") -> None:
    ids: list[str] = list(MOOD_STICKERS.get(mood) or [])
    if not ids:
        for pack_name in STICKER_PACK_NAMES.get(mood) or []:
            ids.extend(await _get_pack_sticker_ids(client, pack_name))

    if not ids:
        LOGGER.warning("No sticker file_ids available for mood=%s", mood)
        return

    try:
        await client.send_sticker(
            message.chat.id,
            random.choice(ids),
            reply_to_message_id=message.id,
        )
    except Exception as exc:
        LOGGER.warning("Sticker send failed: %s", exc)


# Sirf sticker aane par sticker se reply
@app.on_message(filters.sticker & ~BANNED_USERS)
async def ai_sticker_handler(client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not await _is_bot_addressed(client, message):
        return

    mood = random.choice(("happy", "greet", "think"))
    await _send_reply_sticker(client, message, mood=mood)


# Text aane par sirf text reply (random sticker nahi)
@app.on_message(filters.text & ~filters.command([]) & ~BANNED_USERS)
async def ai_chat_handler(client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not await _is_bot_addressed(client, message):
        return

    user_name = _user_display_name(message)
    raw_text = (message.text or message.caption or "").strip()

    me = getattr(client, "me", None)
    if me and getattr(me, "username", None):
        uname = me.username
        raw_text = raw_text.replace(f"@{uname}", "").replace(f"@{uname.lower()}", "").strip()
    if not raw_text:
        raw_text = "hello"

    reply_ctx = None
    if message.reply_to_message:
        reply_ctx = (
            message.reply_to_message.text
            or message.reply_to_message.caption
            or ""
        ).strip() or None

    try:
        await client.send_chat_action(message.chat.id, ChatAction.TYPING)
    except Exception:
        pass

    reply, reason = await _ask_gemini(
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        user_name=user_name,
        prompt=raw_text,
        reply_context=reply_ctx,
    )

    key = (message.chat.id, message.from_user.id)
    last_reply = (CHAT_SESSIONS.get(key) or {}).get("last_reply", "")

    if not reply:
        reply = _natural_fallback(raw_text, user_name, last_reply, reason)
        CHAT_SESSIONS.setdefault(
            key, {"name": user_name, "history": [], "last_reply": "", "updated": time.monotonic()}
        )["last_reply"] = reply

    await message.reply_text(reply)
