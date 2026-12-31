import asyncio
import html
import os
import re
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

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

_SMALL_CAPS_MAP = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "ᴀʙᴄᴅᴇғɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢᴀʙᴄᴅᴇғɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ",
)


def _sc(text: str) -> str:
    return text.translate(_SMALL_CAPS_MAP)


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


def _add_me_markup() -> InlineKeyboardMarkup:
    username = (getattr(app, "username", None) or "").lstrip("@")
    url = f"https://t.me/{username}?startgroup=true" if username else "https://t.me/"
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("𝔸𝕕𝕕 𝕄𝕖 ✦", url=url)]]
    )


async def _run_tag_loop(
    message: Message,
    mode: str,
    raw_text: str,
    batch_size: int = 10,
):
    chat_id = message.chat.id
    if chat_id in SPAM_CHATS:
        return await message.reply_text(
            f"✦ {_sc('tagging already running')}...", quote=True
        )

    safe_text = html.escape(raw_text)

    members = []
    seen_ids = set()

    if mode == "all":
        async for m in app.get_chat_members(chat_id):
            if (
                m.user
                and not m.user.is_bot
                and not m.user.is_deleted
                and m.user.id not in seen_ids
            ):
                seen_ids.add(m.user.id)
                members.append(m.user)
    elif mode == "admin":
        async for m in app.get_chat_members(
            chat_id, filter=filters.chat_members_filter.ADMINISTRATORS
        ):
            if (
                m.user
                and not m.user.is_bot
                and not m.user.is_deleted
                and m.user.id not in seen_ids
            ):
                seen_ids.add(m.user.id)
                members.append(m.user)
    elif mode == "owner":
        async for m in app.get_chat_members(chat_id):
            if (
                not m.user
                or m.user.is_bot
                or m.user.is_deleted
                or m.user.id in seen_ids
            ):
                continue
            if (
                m.status == ChatMemberStatus.OWNER
                or m.user.id in OWNER_IDS
                or m.user.id in SUDOERS
            ):
                seen_ids.add(m.user.id)
                members.append(m.user)

    if not members:
        return await message.reply_text(
            f"✦ {_sc('no users found to tag')}.", quote=True
        )

    SPAM_CHATS.add(chat_id)
    tagged_count = 0
    total_batches = (len(members) + batch_size - 1) // batch_size

    done_label = {
        "all": _sc("all tags done"),
        "admin": _sc("admin tags done"),
        "owner": _sc("owner tags done"),
    }.get(mode, _sc("tags done"))

    try:
        for batch_idx, i in enumerate(range(0, len(members), batch_size), start=1):
            if chat_id not in SPAM_CHATS:
                break

            chunk = members[i : i + batch_size]
            tagged_count += len(chunk)
            member_lines = "\n".join(f"✦ {_mention_html(u)}" for u in chunk)
            is_last = batch_idx == total_batches

            text = (
                f"<blockquote><b>{safe_text}</b></blockquote>\n"
                f"<blockquote>{member_lines}</blockquote>"
            )
            if is_last:
                text += (
                    f"\n✦ <b>{done_label} • {tagged_count} {_sc('tagged')}</b>"
                )

            await app.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=_add_me_markup() if is_last else None,
                disable_web_page_preview=True,
            )
            if not is_last:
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
        return await message.reply_text(
            f"✦ {_sc('admins and owner only')}.", quote=True
        )

    if message.command and len(message.command) > 1:
        raw_text = message.text.split(None, 1)[1].strip()
    elif message.text and message.text.lower().startswith("@all"):
        raw_text = message.text[4:].strip() or "Sab aa jao!"
    else:
        raw_text = "Sab aa jao!"

    await _run_tag_loop(message, mode="all", raw_text=raw_text, batch_size=10)


@app.on_message(
    filters.command(["atag", "admintag", "admins", "admin", "staff"]) & filters.group
)
async def tag_admins_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text(
            f"✦ {_sc('admins and owner only')}.", quote=True
        )

    raw_text = (
        message.text.split(None, 1)[1].strip()
        if len(message.command) > 1
        else "Admins attention!"
    )
    await _run_tag_loop(message, mode="admin", raw_text=raw_text, batch_size=10)


@app.on_message(
    filters.command(["otag", "ownertag", "owner", "owners", "sudo"]) & filters.group
)
async def tag_owner_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text(
            f"✦ {_sc('admins and owner only')}.", quote=True
        )

    raw_text = (
        message.text.split(None, 1)[1].strip()
        if len(message.command) > 1
        else "Owner/Sudo attention!"
    )
    await _run_tag_loop(message, mode="owner", raw_text=raw_text, batch_size=10)


@app.on_message(
    filters.command(
        [
            "cancel",
            "stopall",
            "cancelall",
            "tagoff",
            "stoptag",
            "stopadmin",
            "stopowner",
        ]
    )
    & filters.group
)
async def stop_tag_handler(_, message: Message):
    if not message.from_user or not await _is_admin_or_owner(
        message.chat.id, message.from_user.id
    ):
        return await message.reply_text(
            f"✦ {_sc('admins and owner only')}.", quote=True
        )

    SPAM_CHATS.discard(message.chat.id)
    await message.reply_text(f"✦ {_sc('tagging stopped')}.", quote=True)
