import asyncio
import logging
import os
import random
import re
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

# (chat_id, user_id) -> state
CHAT_SESSIONS: dict[tuple[int, int], dict] = {}

SYSTEM_PROMPT = (
    "Tum ek bilkul real insaan jaisi smart, bindas, masti-khor, thodi savage aur expressive ladki ho — tumhara naam Gemini hai. "
    "Hamesha natural Hinglish mein baat karo, jaise Baka / real dost group chat mein baat karte hain. "
    "Kabhi bhi robot, AI ya customer-care jaisi lines mat bolo. "
    "Har reply mein natural aur thode extra emojis lagao (jaise ✨, 🙄, 😒, 😤, 👀, 😂, 🔥, 💀, 🫶, 😌, 🫠) — par bilkul cringe mat lagne do. "
    "SABSE ZAROORI RULE: Pichle replies (recent_replies) ko kabhi repeat mat karo! Agar user wahi baat dobara puche (jaise 'bot', 'kkrh', 'naam'), to har baar naya angle, naya tone aur naya reply do. "
    "Agar koi tumhe 'bot' bole to kabhi ek hi line mat bolo — pehle halka taana, phir chidh, phir full savage/sarcastic jawab do ki tum bot nahi Gemini ho. "
    "Agar koi gaali de ya badtameezi kare to mood/escalation ke hisaab se alag-alag gussa aur comeback do. "
    "Har tarah ke sawal (GK, coding, feelings, random yaad jaise 'woh din kitna mast tha') ka real insaan jaisa jawab do. "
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

BOT_CALLOUT_LINES = [
    "Bot? Aankhein khol ke dekh, Gemini hoon 🙄✨",
    "Kitni baar bolna padega yaar, samajh nahi aata kya? Main bot nahi hoon 😒🔥",
    "Abey dimaag mein bhoosa bhara hai kya? Gemini naam hai mera, bot nahi 😤👀",
    "Haan bhai tu jeet gaya, main microwave hoon ab khush? 💀🙄",
    "Ek hi record bajaye ja raha hai, thoda update ho ja — Gemini bolte hain mujhe 🫠😒",
]

ABUSE_LINES = [
    "Zabaan sambhal ke, zyada hero banne ki zaroorat nahi 😤🔥",
    "Wah kya sanskar hain, full 100/100 💀🙄",
    "Mera mood kharab karne ka tender tujhe kisne diya? 😒⚡",
    "Chilla le jitna chillana hai, farak nahi padta 💅😌",
]

FOOD_LINES = [
    "Haan kha liya mast, tu bhukha baitha hai kya? 😌🍜",
    "Pet full hai abhi, tu bata kya udaaya aaj? 👀✨",
    "Khana ho gaya yaar, ab chai/coffee ka mann kar raha hai ☕🫠",
]

DOING_LINES = [
    "Kuch khaas nahi, bas yahan tamasha dekh rahi hoon 👀✨",
    "Timepass chal raha hai full, tu bol kya scene hai? 😌🔥",
    "Bas tum logon ki baatein sun rahi hoon, kaafi entertainment hai 😂💅",
]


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


def _get_session(chat_id: int, user_id: int, user_name: str) -> dict:
    key = (chat_id, user_id)
    s = CHAT_SESSIONS.setdefault(
        key,
        {
            "name": user_name,
            "history": [],
            "recent_replies": [],
            "last_reply": "",
            "bot_calls": 0,
            "abuse_calls": 0,
            "repeat_counts": {},
            "updated": time.monotonic(),
        },
    )
    s["name"] = user_name
    s["updated"] = time.monotonic()
    return s


def _normalize_prompt(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").lower().strip())
    t = re.sub(r"[^\w\s]", "", t)
    return t


def _is_name_question(text: str) -> bool:
    t = (text or "").lower().strip()
    return any(
        k in t
        for k in ("mera name", "mera naam", "name kya", "naam kya", "kaun hoon", "who am i", "my name")
    )


def _is_date_question(text: str) -> bool:
    t = (text or "").lower().strip()
    return any(k in t for k in ("date", "tarik", "tarikh", "aaj kya din", "day kya", "time kya"))


def _is_bot_callout(text: str) -> bool:
    t = (text or "").lower()
    return bool(re.search(r"\b(bot|b0t|bo+t)\b", t))


def _is_abuse(text: str) -> bool:
    t = (text or "").lower()
    return any(k in t for k in ("gaali", "chutiya", "gandu", "pagal", "bakwas", "stupid", "idiot", "bc", "mc"))


def _pick_non_repeating(pool: list[str], state: dict, counter_key: str) -> str:
    recent = set(state.get("recent_replies") or [])
    candidates = [x for x in pool if x not in recent]
    if not candidates:
        candidates = list(pool)
    idx = state.get(counter_key, 0) % len(candidates)
    choice = candidates[idx]
    state[counter_key] = state.get(counter_key, 0) + 1
    return choice


def _record_reply(state: dict, reply: str) -> None:
    recent: list[str] = state.setdefault("recent_replies", [])
    recent.append(reply)
    state["recent_replies"] = recent[-10:]
    state["last_reply"] = reply


def _natural_fallback(text: str, user_name: str, state: dict, reason: str = "") -> str:
    t = (text or "").lower().strip()
    norm = _normalize_prompt(text)
    rep_counts: dict[str, int] = state.setdefault("repeat_counts", {})
    rep_counts[norm] = rep_counts.get(norm, 0) + 1
    repeat_n = rep_counts[norm]

    if _is_name_question(t):
        opts = [
            f"{user_name} ✨",
            f"Abhi ke hisaab se {user_name} dikh raha hai 👀",
            f"Naam to {user_name} hai bhai 😌",
        ]
        reply = _pick_non_repeating(opts, state, "name_idx")
    elif _is_date_question(t):
        now_str = _now_ist_str()
        opts = [
            f"Aaj {now_str} hai 🗓️✨",
            f"IST ke hisaab se abhi {now_str} chal raha hai ⏰👀",
            f"Calendar check kiya — {now_str} hai 📅😌",
        ]
        reply = _pick_non_repeating(opts, state, "date_idx")
    elif _is_bot_callout(t):
        state["bot_calls"] = state.get("bot_calls", 0) + 1
        lvl = min(state["bot_calls"] - 1, len(BOT_CALLOUT_LINES) - 1)
        base = BOT_CALLOUT_LINES[lvl]
        if base in (state.get("recent_replies") or []):
            base = _pick_non_repeating(BOT_CALLOUT_LINES, state, "bot_idx")
        reply = base
    elif _is_abuse(t):
        state["abuse_calls"] = state.get("abuse_calls", 0) + 1
        reply = _pick_non_repeating(ABUSE_LINES, state, "abuse_idx")
    elif any(k in t for k in ("khana", "kha liya", "kya khaya")):
        reply = _pick_non_repeating(FOOD_LINES, state, "food_idx")
    elif any(k in t for k in ("kya kar", "kkrh", "doing")):
        reply = _pick_non_repeating(DOING_LINES, state, "doing_idx")
    elif any(k in t for k in ("woh din", "wo din", "yaad hai", "mast tha")):
        opts = [
            "Kaun sa din bhai, thoda context to de 👀✨",
            "Aise vague mat bol, kaunsa flashback chala raha hai? 😂🔥",
            "Memory blur hai thodi, date ya scene bata tab samjhu 🫠😌",
        ]
        reply = _pick_non_repeating(opts, state, "mem_idx")
    elif "kaisi" in t or "kaise" in t:
        opts = [
            "Badhiya ekdum, tu suna kya chal raha hai? ✨😌",
            "Full mast mood mein hoon, tumhara kya haal? 🔥👀",
            "Zinda hoon aur kaafi, tu bata? 😂🫶",
        ]
        reply = _pick_non_repeating(opts, state, "how_idx")
    elif any(k in t for k in ("hi", "hello", "hey", "hlo")):
        opts = [
            "Haan bol, kya scene hai? 👋✨",
            "Yo! Aaj kaunsa toofan laaye ho? 👀🔥",
            "Sun rahi hoon, shuru kar 😌🫶",
        ]
        reply = _pick_non_repeating(opts, state, "hi_idx")
    else:
        pool = [
            "Ek sec, line thodi atak gayi — dubara bol na 👀✨",
            "Hmm suna maine, par abhi dimaag sync nahi ho pa raha 🫠",
            "Ruko ek minute, thoda delay chal raha hai 🔥😒",
            "Aaj servers thode nakhre dikha rahe hain, ek baar aur try kar 💀😌",
        ]
        reply = _pick_non_repeating(pool, state, "gen_idx")

    if repeat_n > 1 and reply in (state.get("recent_replies") or []):
        suffix = random.choice([" 🙄", " 🔥", " 👀", " 💀", " ✨"])
        reply = f"{reply}{suffix}"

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
            "temperature": 1.05,
            "topP": 0.95,
            "maxOutputTokens": 750,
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

    state = _get_session(chat_id, user_id, user_name)
    norm = _normalize_prompt(prompt)
    rep_counts: dict[str, int] = state.setdefault("repeat_counts", {})
    rep_counts[norm] = rep_counts.get(norm, 0) + 1
    repeat_n = rep_counts[norm]

    if _is_bot_callout(prompt):
        state["bot_calls"] = state.get("bot_calls", 0) + 1
    if _is_abuse(prompt):
        state["abuse_calls"] = state.get("abuse_calls", 0) + 1

    enriched = f"[Replied: {reply_context[:250]}]\n{prompt}" if reply_context else prompt

    history: list[dict] = state["history"]
    contents = list(history)
    contents.append({"role": "user", "parts": [{"text": enriched}]})

    recent_list = state.get("recent_replies") or []
    recent_hint = " | ".join(recent_list[-5:]) if recent_list else "none"

    dynamic_system = (
        f"{SYSTEM_PROMPT} "
        f"Current IST date/time: {_now_ist_str()}. "
        f"User's name (only reveal if asked): {user_name}. "
        f"User bot_calls={state.get('bot_calls', 0)}, abuse_calls={state.get('abuse_calls', 0)}, "
        f"this_exact_message_repeat_count={repeat_n}. "
        f"DO NOT repeat or closely paraphrase these recent replies: [{recent_hint}]."
    )

    timeout = aiohttp.ClientTimeout(total=22, connect=6)
    last_reason = "unknown"
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for model in MODELS:
            reply, reason = await _call_gemini_model(
                session, api_key, model, dynamic_system, contents
            )
            if reply:
                if reply in recent_list:
                    reply = f"{reply} {random.choice(['🙄', '🔥', '👀', '💀'])}"
                history.append({"role": "user", "parts": [{"text": enriched}]})
                history.append({"role": "model", "parts": [{"text": reply}]})
                state["history"] = history[-22:]
                _record_reply(state, reply)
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

    mood = random.choice(("happy", "greet", "think", "angry"))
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

    state = _get_session(message.chat.id, message.from_user.id, user_name)

    if not reply:
        reply = _natural_fallback(raw_text, user_name, state, reason)
        _record_reply(state, reply)

    await message.reply_text(reply)
