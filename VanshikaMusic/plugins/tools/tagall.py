import asyncio
import html
import re
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.errors import FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from VanshikaMusic import app
from config import BANNED_USERS

try:
    from pyrogram.enums import ChatMembersFilter
except Exception:
    ChatMembersFilter = None

ACTIVE_TAGS: dict[int, bool] = {}
SEEN_MEMBERS: dict[int, dict[int, tuple[str, bool]]] = {}

TAG_TRIGGER_RE = re.compile(
    r"^(?:[/.]?(?:tagall|all|mentionall|tag|admins|tagadmins)|@(?:all|tagall|mentionall)|alltag|tagall|mentionall)(?:@\w+)?(?:\s+|$)",
    re.IGNORECASE,
)
STOP_TRIGGER_RE = re.compile(
    r"^[/.]?(?:cancel|stoptag|tagoff|stopall|stop)(?:@\w+)?$",
    re.IGNORECASE,
)


def _add_me_keyboard() -> InlineKeyboardMarkup:
    bot_username = getattr(app, "username", None) or "GeminiMusicsbot"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text="Add Me",
                    url=f"https://t.me/{bot_username}?startgroup=true",
                )
            ]
        ]
    )


def _user_display_name(user) -> str:
    if not user:
        return "User"
    full = " ".join(
        p for p in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if p
    ).strip()
    return full or getattr(user, "username", "") or str(user.id)


def _record_user(chat_id: int, user):
    if not user or getattr(user, "is_deleted", False):
        return
    bucket = SEEN_MEMBERS.setdefault(chat_id, {})
    bucket[user.id] = (_user_display_name(user), bool(getattr(user, "is_bot", False)))


@app.on_message(filters.group, group=-10)
async def _track_group_members(client, message: Message):
    if message.chat:
        _record_user(message.chat.id, message.from_user)
        if message.new_chat_members:
            for m in message.new_chat_members:
                _record_user(message.chat.id, m)
        if message.reply_to_message and message.reply_to_message.from_user:
            _record_user(message.chat.id, message.reply_to_message.from_user)


async def _is_admin(client, chat_id: int, user_id: int) -> bool:
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in (
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        )
    except Exception:
        return True


def _extract_tag_text(message: Message) -> str:
    raw = (message.text or message.caption or "").strip()
    if not raw:
        return ""
    cleaned = TAG_TRIGGER_RE.sub("", raw, count=1).strip()
    return cleaned


def _mention_html(user_id: int, name: str) -> str:
    safe_name = html.escape(name or "User")
    return f'- <a href="tg://user?id={user_id}">{safe_name}</a>'


async def _iter_members_safe(client, chat_id: int, filt):
    try:
        kwargs = {"filter": filt} if filt is not None else {}
        async for member in client.get_chat_members(chat_id, **kwargs):
            user = getattr(member, "user", None)
            if user and not getattr(user, "is_deleted", False):
                yield user
    except Exception:
        return


async def _collect_members(client, chat_id: int, admins_only: bool = False):
    members = []
    seen = set()

    filters_to_try = []
    if admins_only:
        filters_to_try.append(getattr(ChatMembersFilter, "ADMINISTRATORS", "administrators"))
    else:
        if ChatMembersFilter is not None:
            for attr in ("SEARCH", "RECENT", "ADMINISTRATORS", "BOTS"):
                val = getattr(ChatMembersFilter, attr, None)
                if val is not None:
                    filters_to_try.append(val)
        filters_to_try.extend(["administrators", "all", None])

    for filt in filters_to_try:
        got_any = False
        async for user in _iter_members_safe(client, chat_id, filt):
            got_any = True
            if user.id in seen:
                continue
            seen.add(user.id)
            members.append((user.id, _user_display_name(user), bool(getattr(user, "is_bot", False))))
        if admins_only and got_any:
            break

    if not admins_only:
        for uid, (name, is_bot) in SEEN_MEMBERS.get(chat_id, {}).items():
            if uid not in seen:
                seen.add(uid)
                members.append((uid, name, is_bot))

    try:
        me = await client.get_me()
        if me and me.id not in seen:
            seen.add(me.id)
            members.append((me.id, _user_display_name(me), True))
    except Exception:
        pass

    return members


def _is_tag_trigger(_, __, message: Message) -> bool:
    if not message or message.chat is None:
        return False
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return False
    txt = (message.text or message.caption or "").strip()
    return bool(TAG_TRIGGER_RE.match(txt))


def _is_stop_trigger(_, __, message: Message) -> bool:
    if not message or message.chat is None:
        return False
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return False
    txt = (message.text or message.caption or "").strip()
    return bool(STOP_TRIGGER_RE.match(txt))


@app.on_message(filters.create(_is_tag_trigger) & ~BANNED_USERS, group=0)
async def tag_all_handler(client, message: Message):
    if not message.from_user:
        return

    chat_id = message.chat.id
    _record_user(chat_id, message.from_user)

    if not await _is_admin(client, chat_id, message.from_user.id):
        return await message.reply_text("Sirf admins hi tagall chala sakte hain.")

    if ACTIVE_TAGS.get(chat_id):
        return await message.reply_text("Tagging already chal rahi hai. Rokne ke liye /stoptag bhejo.")

    raw_cmd = (message.text or message.caption or "").strip().lower()
    admins_only = raw_cmd.startswith(("/admins", ".admins", "admins", "/tagadmins", ".tagadmins", "tagadmins"))

    custom_text = _extract_tag_text(message)
    if not custom_text and message.reply_to_message:
        custom_text = (message.reply_to_message.text or message.reply_to_message.caption or "").strip()

    caller_name = _user_display_name(message.from_user)
    caller_mention = f'<a href="tg://user?id={message.from_user.id}">{html.escape(caller_name)}</a>'
    safe_msg = html.escape(custom_text) if custom_text else "All Tag"

    members = await _collect_members(client, chat_id, admins_only=admins_only)
    members = [m for m in members if m[0] != message.from_user.id]
    members.insert(0, (message.from_user.id, caller_name, False))

    ACTIVE_TAGS[chat_id] = True
    chunk_size = 5
    total_members = len(members)
    total_chunks = (total_members + chunk_size - 1) // chunk_size
    tagged_count = 0

    try:
        for idx, i in enumerate(range(0, total_members, chunk_size), start=1):
            if not ACTIVE_TAGS.get(chat_id):
                await message.reply_text(
                    f"Tagging rok di gayi. Total tagged: <b>{tagged_count}</b> members.",
                    parse_mode=ParseMode.HTML,
                    reply_markup=_add_me_keyboard(),
                )
                break

            batch = members[i : i + chunk_size]
            lines = []
            for uid, name, is_bot in batch:
                tag = " [BOT]" if is_bot else ""
                lines.append(f"{_mention_html(uid, name)}{tag}")
                tagged_count += 1

            is_last_chunk = idx == total_chunks
            footer_line = (
                f"\n\nTotal Tagged : <code>{tagged_count}</code> members"
                if is_last_chunk
                else ""
            )
            reply_kb = _add_me_keyboard() if is_last_chunk else None

            combined_body = (
                f"<blockquote>"
                f"<b>Quote - {caller_mention}</b>\n"
                f"<i>“{safe_msg}”</i>"
                f"</blockquote>\n\n"
                f"<b>All Tag</b> <code>({idx}/{total_chunks})</code>\n"
                + "\n".join(lines)
                + footer_line
            )

            try:
                await message.reply_text(
                    combined_body,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                    reply_markup=reply_kb,
                )
            except FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
                await message.reply_text(
                    combined_body,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                    reply_markup=reply_kb,
                )
            except Exception:
                plain_body = (
                    f"Quote - {caller_mention}: <i>“{safe_msg}”</i>\n\n"
                    f"All Tag <code>({idx}/{total_chunks})</code>\n"
                    + "\n".join(lines)
                    + footer_line
                )
                try:
                    await message.reply_text(
                        plain_body,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=True,
                        reply_markup=reply_kb,
                    )
                except Exception:
                    pass

            await asyncio.sleep(1.5)
    finally:
        ACTIVE_TAGS[chat_id] = False


@app.on_message(filters.create(_is_stop_trigger) & ~BANNED_USERS, group=0)
async def stop_tag_handler(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    ACTIVE_TAGS[message.chat.id] = False
    await message.reply_text("Tagging stop kar di.")
