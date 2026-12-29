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

# (chat_id, user_id) -> {"name": str, "history": list[dict], "last_reply": str, "updated": float}
CHAT_SESSIONS: dict[tuple[int, int], dict] = {}

FEMALE_SYSTEM_PROMPT = (
    "Tum ek smart, natural, polite aur friendly female Telegram AI assistant ho. "
    "Hamesha Hinglish mein baat karo — bilkul robotic, basic ya repeat lines mat bolo. "
    "Jab koi apna naam puche to seedha aur clean naam batao. "
    "Date, day ya time poochne par IST ke hisaab se bilkul sahi jawab do. "
    "Kabhi gaali mat do, rude mat bano, aur zaroorat se zyada lamba mat likho."
)

# Manual fallback file_ids (agar get_sticker_set available na ho)
MOOD_STICKERS: dict[str, list[str]] = {
    "greet": [],
    "happy": [],
    "think": [],
    "bye": [],
}

# Tumhare 5 sticker packs (t.me/addstickers/<name>)
STICKER_PACK_NAMES: dict[str, list[str]] = {
    "greet": [
        "Bubulovedudu_by_stickersthiefbot",
    ],
    "happy": [
        "Bubududu85041_by_stickersthiefbot",
        "Bubududu856_by_stickersthiefbot",
        "user_8596784023_video_6_by_im_bakabot",
    ],
    "think": [
        "Bubududu851_by_stickersthiefbot",
    ],
    "bye": [
        "Bubulovedudu_by_stickersthiefbot",
    ],
}

_PACK_FILE_IDS_CACHE: dict[str, list[str]] = {}
STICKER_CHANCE = 0.5  # 0.0 se 1.0 ke beech


def _get_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or _CONFIG_GEMINI_KEY or "").strip()


def _debug_enabled() -> bool:
    return (os.getenv("AI_DEBUG") or "").strip().lower() in ("1", "true", "yes")


def _now_ist_str() -> str:
    now = datetime.now(IST)
    return now.strftime("%d %B %Y, %A, %I:%M %p IST")


def _user_display_name(message: Message) -> str:
    u = message.from_user
    if not u:
        return "User"
    full = " ".join(p for p in (u.first_name, u.last_name) if p).strip()
    return full or (f"@{u.username}" if u.username else f"User {u.id}")


def _is_name_question(text: str) -> bool:
    t = (text or "").lower().strip()
    return any(k in t for k in ("mera name", "mera naam", "name kya", "naam kya", "kaun hoon", "who am i"))


def _is_date_question(text: str) -> bool:
    t = (text or "").lower().strip()
    return any(k in t for k in ("date", "tarik", "tarikh", "aaj kya din", "day kya", "time kya"))


def _pick_sticker_mood(text: str) -> str:
    t = (text or "").lower()
    if any(w in t for w in ("hi", "hello", "hey", "namaste")):
        return "greet"
    if any(w in t for w in ("bye", "gn", "good night", "chal")):
        return "bye"
    if any(w in t for w in ("name", "naam", "date", "tarik", "kaun", "kyu", "kaise", "kkrh")):
        return "think"
    return "happy"


def _smart_fallback(text: str, user_name: str, last_reply: str, reason: str = "") -> str:
    t = (text or "").lower().strip()
    if _is_name_question(t):
        reply = user_name
    elif _is_date_question(t):
        reply = f"Aaj {_now_ist_str()} hai."
    elif any(k in t for k in ("kya kar", "kkrh", "doing")):
        reply = f"Bas {user_name}, group sambhal rahi hoon. Tum batao kya chal raha hai?"
    elif "kaisi" in t or "kaise" in t:
        reply = f"Main badhiya hoon {user_name}, tum sunao?"
    elif any(k in t for k in ("hello", "hi", "hey")):
        reply = f"Hey {user_name}! Kya haal hai?"
    else:
        choices = [
            f"Sun rahi hoon {user_name}, abhi AI server se live jawab nahi aa paaya — thodi der mein try karna.",
            f"Hmm {user_name}, abhi response engine busy hai, ek baar aur puch ke dekho.",
            f"Main yahin hoon {user_name}, bas abhi Gemini API connect nahi ho pa rahi.",
        ]
        reply = random.choice(choices)

    if reply == last_reply and not (_is_name_question(t) or _is_date_question(t)):
        reply = f"{reply} ✨"

    if _debug_enabled() and reason:
        return f"{reply}\n[AI_DEBUG: {reason}]"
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
            "temperature": 0.85,
            "topP": 0.95,
            "maxOutputTokens": 400,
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
                    await asyncio.sleep(1.2)
                    continue
                return None, reason
        except Exception as exc:
            reason = f"{model}:EXC:{type(exc).__name__}"
            if attempt == 0:
                await asyncio.sleep(0.8)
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
        return None, "missing_GEMINI_API_KEY"
    if aiohttp is None:
        return None, "missing_aiohttp"

    key = (chat_id, user_id)
    session_data = CHAT_SESSIONS.setdefault(
        key,
        {"name": user_name, "history": [], "last_reply": "", "updated": time.monotonic()},
    )
    session_data["name"] = user_name
    session_data["updated"] = time.monotonic()

    if reply_context:
        enriched_prompt = f"[Replied message: {reply_context[:250]}]\nUser ({user_name}): {prompt}"
    else:
        enriched_prompt = f"User ({user_name}): {prompt}"

    history: list[dict] = session_data["history"]
    contents = list(history)
    contents.append({"role": "user", "parts": [{"text": enriched_prompt}]})

    dynamic_system = (
        f"{FEMALE_SYSTEM_PROMPT} Current user name is '{user_name}'. "
        f"Current date/time is '{_now_ist_str()}'. "
        "Agar user apna naam puche to seedha aur clean sirf yahi naam batao."
    )

    timeout = aiohttp.ClientTimeout(total=20, connect=6)
    last_reason = "unknown"
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for model in MODELS:
            reply, reason = await _call_gemini_model(
                session, api_key, model, dynamic_system, contents
            )
            if reply:
                history.append({"role": "user", "parts": [{"text": enriched_prompt}]})
                history.append({"role": "model", "parts": [{"text": reply}]})
                session_data["history"] = history[-18:]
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


async def _maybe_send_sticker(client, message: Message, raw_text: str) -> None:
    mood = _pick_sticker_mood(raw_text)
    ids: list[str] = list(MOOD_STICKERS.get(mood) or [])

    if not ids:
        for pack_name in STICKER_PACK_NAMES.get(mood) or []:
            ids.extend(await _get_pack_sticker_ids(client, pack_name))

    if not ids or random.random() > STICKER_CHANCE:
        return

    try:
        await client.send_sticker(
            message.chat.id,
            random.choice(ids),
            reply_to_message_id=message.id,
        )
    except Exception as exc:
        LOGGER.warning("Sticker send failed: %s", exc)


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
        reply = _smart_fallback(raw_text, user_name, last_reply, reason)
        CHAT_SESSIONS.setdefault(
            key, {"name": user_name, "history": [], "last_reply": "", "updated": time.monotonic()}
        )["last_reply"] = reply

    await message.reply_text(reply)
    await _maybe_send_sticker(client, message, raw_text)
