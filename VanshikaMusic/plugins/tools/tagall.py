import asyncio
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType
from pyrogram.errors import FloodWait
from pyrogram.types import Message

from VanshikaMusic import app
from config import BANNED_USERS

SPAM_CHATS = set()


async def is_admin(chat_id: int, user_id: int) -> bool:
    try:
        member = await app.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


@app.on_message(
    filters.command(["tagall", "all", "mentionall"], prefixes=["/", "@", "."])
    & filters.group
    & ~BANNED_USERS
)
async def tag_all_members(client, message: Message):
    chat_id = message.chat.id

    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return await message.reply_text("This command only works in groups.")

    if not message.from_user or not await is_admin(chat_id, message.from_user.id):
        return await message.reply_text("Only admins can use tag-all.")

    if chat_id in SPAM_CHATS:
        return await message.reply_text("Tagging is already running in this chat. Use /cancel to stop.")

    if message.reply_to_message:
        custom_text = message.reply_to_message.text or message.reply_to_message.caption or ""
    else:
        parts = message.text.split(None, 1)
        custom_text = parts[1] if len(parts) > 1 else ""

    SPAM_CHATS.add(chat_id)
    count = 0
    mentions = []

    try:
        async for member in client.get_chat_members(chat_id):
            if chat_id not in SPAM_CHATS:
                break

            user = member.user
            if not user or user.is_bot or user.is_deleted:
                continue

            mentions.append(f"[{user.first_name}](tg://user?id={user.id})")
            count += 1

            if len(mentions) == 5:
                text = f"{custom_text}\n\n" if custom_text else ""
                text += " • ".join(mentions)
                try:
                    await client.send_message(chat_id, text, disable_web_page_preview=True)
                except FloodWait as e:
                    await asyncio.sleep(e.value)
                except Exception:
                    pass
                mentions = []
                await asyncio.sleep(2)

        if mentions and chat_id in SPAM_CHATS:
            text = f"{custom_text}\n\n" if custom_text else ""
            text += " • ".join(mentions)
            try:
                await client.send_message(chat_id, text, disable_web_page_preview=True)
            except Exception:
                pass

        if chat_id in SPAM_CHATS:
            await message.reply_text(f"Tagging finished. Total tagged: {count}")
    finally:
        SPAM_CHATS.discard(chat_id)


@app.on_message(
    filters.command(["cancel", "stoptag", "tagoff"], prefixes=["/", "."])
    & filters.group
    & ~BANNED_USERS
)
async def cancel_tag_all(client, message: Message):
    chat_id = message.chat.id
    if not message.from_user or not await is_admin(chat_id, message.from_user.id):
        return await message.reply_text("Only admins can stop tagging.")

    if chat_id not in SPAM_CHATS:
        return await message.reply_text("No tagging is currently running.")

    SPAM_CHATS.discard(chat_id)
    await message.reply_text("Tagging stopped.")
