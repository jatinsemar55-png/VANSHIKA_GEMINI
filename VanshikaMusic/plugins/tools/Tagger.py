import asyncio
import html
import os
import re
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message

from VanshikaMusic import app

try:
    from config import OWNER_ID as CONFIG_OWNER_ID
except Exception:
    CONFIG_OWNER_ID = 0

try:
    from VanshikaMusic.misc import SUDOERS
except Exception:
    SUDOERS = set()

OWNER_IDS = set()
if CONFIG_OWNER_ID:
    if isinstance(CONFIG_OWNER_ID, (list, tuple, set)):
        OWNER_IDS.update(int(x) for x in CONFIG_OWNER_ID if x)
    else:
        OWNER_IDS.add(int(CONFIG_OWNER_ID))

_env_owner = os.getenv("OWNER_ID", "").strip()
if _env_owner.isdigit():
    OWNER_IDS.add(int(_env_owner))

SPAM_CHATS = set()


def _mention_html(user) -> str:
    name = html.escape((user.first_name or "Member").strip())
    return f'<a href="tg://user?id={user.id}">{name}</a>'


async def _is_admin_or_owner(chat_id: int, user_id: int) -> bool:
    if user_id in OWNER_IDS or user_id in SUDOERS:
        return True
    try:
        member = await app.get_chat_member(chat_id, user_id)
        return member.status in (
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        )
    except Exception:
        return False


async def _run_tag_loop(
    message: Message,
    mode: str,
    raw_text: str,
    batch_size: int = 5,
):
    chat_id = message.chat.id
    if chat_id in SPAM_CHATS:
        return await message.reply_text("Tagging pehle se chal rahi hai.", quote=True)

    safe_text = html.escape(raw_text)

    members = []
    seen_ids = set()

    if mode == "all":
        async for m in app.get_chat_members(chat_id):
            if m.user and not m.user.is_bot and not m.user.is_deleted and m.user.id not in seen_ids:
                seen_ids.add(m.user.id)
                members.append(m.user)
    elif mode == "admin":
        async for m in app.get_chat_members(
            chat_id, filter=filters.chat_members_filter.ADMINISTRATORS
        ):
            if m.user and not m.user.is_bot and not m.user.is_deleted and m.user.id not in seen_ids:
                seen_ids.add(m.user.id)
                members.append(m.user)
    elif mode == "owner":
        async for m in app.get_chat_members(chat_id):
            if not m.user or m.user.is_bot or m.user.is_deleted or m.user.id in seen_ids:
                continue
            if (
                m.status == ChatMemberStatus.OWNER
                or m.user.id in OWNER_IDS
                or m.user.id in SUDOERS
            ):
                seen_ids.add(m.user.id)
                members.append(m.user)

    if not members:
        return await message.reply_text("Tag karne ke liye koi user nahi mila.", quote=True)

    SPAM_CHATS.add(chat_id)
    tagged_count = 0
    header_label = {
        "all": "ALL TAG",
        "admin": "ADMIN TAG",
        "owner": "OWNER TAG",
    }.get(mode, "TAG")

    try:
        for i in range(0, len(members), batch_size):
            if chat_id not in SPAM_CHATS:
                break

            chunk = members[i : i + batch_size]
            tagged_count += len(chunk)
            member_lines = "\n".join(f"◉ {_mention_html(u)}" for u in chunk)

            text = (
                f"{safe_text}\n\n"
                f"<blockquote>{member_lines}</blockquote>\n\n"
                f"🏆 <b>{header_label} • TOTAL {tagged_count} USERS TAGS DONE...</b>"
            )

            await app.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_to_message_id=message.id,
                disable_web_page_preview=True,
            )
            await asyncio.sleep(2.5)
    finally:
        SPAM_CHATS.discard(chat_id)


@app.on_message(
    (
        filters.command(["all", "tagall", "mentionall"])
        | filters.regex(r"^@all(?:\s|$)", re.IGNORECASE)
    )
    & filters.group
)
async def tag_all_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text("Sirf Admins/Owner hi tag chala sakte hain.", quote=True)

    if message.command and len(message.command) > 1:
        raw_text = message.text.split(None, 1)[1].strip()
    elif message.text and message.text.lower().startswith("@all"):
        raw_text = message.text[4:].strip() or "Sab aa jao!"
    else:
        raw_text = "Sab aa jao!"

    await _run_tag_loop(message, mode="all", raw_text=raw_text, batch_size=5)


@app.on_message(
    filters.command(["admins", "admin", "staff", "admintag"]) & filters.group
)
async def tag_admins_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text("Sirf Admins/Owner hi admin tag chala sakte hain.", quote=True)

    raw_text = (
        message.text.split(None, 1)[1].strip()
        if len(message.command) > 1
        else "Admins attention!"
    )
    await _run_tag_loop(message, mode="admin", raw_text=raw_text, batch_size=5)


@app.on_message(
    filters.command(["owner", "owners", "sudo", "ownertag"]) & filters.group
)
async def tag_owner_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text("Sirf Admins/Owner hi owner tag chala sakte hain.", quote=True)

    raw_text = (
        message.text.split(None, 1)[1].strip()
        if len(message.command) > 1
        else "Owner/Sudo attention!"
    )
    await _run_tag_loop(message, mode="owner", raw_text=raw_text, batch_size=5)


@app.on_message(
    filters.command(["stopall", "cancelall", "tagoff", "stoptag", "cancel"])
    & filters.group
)
async def stop_tag_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text("Sirf Admins/Owner hi tagging rok sakte hain.", quote=True)

    SPAM_CHATS.discard(message.chat.id)
    await message.reply_text("Tagging rok di gayi hai.", quote=True)
    
