import asyncio
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.errors import FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from VanshikaMusic import app
from config import BANNED_USERS

ACTIVE_TAGS: dict[int, bool] = {}

TAG_COMMANDS = ["tagall", "all", "mentionall", "admins"]
STOP_COMMANDS = ["cancel", "stoptag", "tagoff", "stopall"]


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


async def _is_admin(client, chat_id: int, user_id: int) -> bool:
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in (
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        )
    except Exception:
        return False


def _extract_tag_text(message: Message) -> str:
    raw = message.text or message.caption or ""
    parts = raw.split(None, 1)
    if len(parts) < 2:
        return ""
    text = parts[1].strip()
    lower = text.lower()
    if lower.startswith("@all "):
        return text[5:].strip()
    if lower == "@all":
        return ""
    return text


def _mention_html(user_id: int, name: str, emoji: str = "🔵") -> str:
    safe_name = html.escape(name or "User")
    return f'{emoji} <a href="tg://user?id={user_id}">{safe_name}</a>'


async def _collect_members(client, chat_id: int, admins_only: bool = False):
    members = []
    seen = set()
    try:
        filter_mode = "administrators" if admins_only else "all"
        async for member in client.get_chat_members(chat_id, filter=filter_mode):
            user = getattr(member, "user", None)
            if not user or getattr(user, "is_deleted", False):
                continue
            if user.id in seen:
                continue
            seen.add(user.id)
            full_name = (
                " ".join(
                    p for p in [getattr(user, "first_name", ""), getattr(user, "last_name", "")] if p
                ).strip()
                or getattr(user, "username", "")
                or str(user.id)
            )
            members.append((user.id, full_name, bool(getattr(user, "is_bot", False))))
    except Exception:
        pass
    return members


@app.on_message(
    (filters.command(TAG_COMMANDS, prefixes=["/", "."]) | filters.regex(r"^@all(?:\s|$)"))
    & filters.group
    & ~BANNED_USERS
)
async def tag_all_handler(client, message: Message):
    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not message.from_user:
        return

    if not await _is_admin(client, message.chat.id, message.from_user.id):
        return await message.reply_text("Sirf admins hi tagall chala sakte hain.")

    chat_id = message.chat.id
    if ACTIVE_TAGS.get(chat_id):
        return await message.reply_text("Tagging already chal rahi hai. Rokne ke liye /stoptag bhejo.")

    custom_text = _extract_tag_text(message)
    if not custom_text and message.reply_to_message:
        custom_text = (message.reply_to_message.text or message.reply_to_message.caption or "").strip()

    cmd_name = message.command[0].lower() if message.command else ""
    admins_only = cmd_name == "admins"

    caller_name = (
        " ".join(
            p for p in [getattr(message.from_user, "first_name", ""), getattr(message.from_user, "last_name", "")] if p
        ).strip()
        or "Boss"
    )
    caller_mention = f'<a href="tg://user?id={message.from_user.id}">{html.escape(caller_name)}</a>'
    safe_msg = html.escape(custom_text) if custom_text else "All Tag"

    members = await _collect_members(client, chat_id, admins_only=admins_only)
    if not members:
        return await message.reply_text("Members fetch nahi ho paaye.")

    # Ensure caller is included in the tag list too
    if all(uid != message.from_user.id for uid, _, _ in members):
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
                lines.append(f"{_mention_html(uid, name, '🔵')}{tag}")
                tagged_count += 1

            is_last_chunk = idx == total_chunks
            footer_line = (
                f"\n\n✦ <b>Total Tagged :</b> <code>{tagged_count}</code> members"
                if is_last_chunk
                else ""
            )
            reply_kb = _add_me_keyboard() if is_last_chunk else None

            combined_body = (
                f"<blockquote>"
                f"🟢 <b>{caller_mention}</b>\n"
                f"<i>“{safe_msg}”</i>"
                f"</blockquote>\n\n"
                f"🔵 <b>ALL TAG</b> <code>({idx}/{total_chunks})</code>\n"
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
                pass

            await asyncio.sleep(1.5)
    finally:
        ACTIVE_TAGS[chat_id] = False


@app.on_message(filters.command(STOP_COMMANDS, prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def stop_tag_handler(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    ACTIVE_TAGS[message.chat.id] = False
    await message.reply_text("Tagging stop kar di.")
