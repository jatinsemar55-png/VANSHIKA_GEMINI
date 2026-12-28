import asyncio
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.errors import FloodWait
from pyrogram.types import Message

from VanshikaMusic import app
from config import BANNED_USERS

ACTIVE_TAG_CHATS = set()


async def is_admin(chat_id: int, user_id: int) -> bool:
    try:
        member = await app.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


def format_mention(user) -> str:
    name = (user.first_name or user.username or "Member").strip()
    safe_name = html.escape(name)
    return f'<a href="tg://user?id={user.id}">{safe_name}</a>'


@app.on_message(
    filters.command(["all", "tagall", "mentionall"], prefixes=["/", "@", "."])
    & filters.group
    & ~BANNED_USERS
)
async def tag_all_members(client, message: Message):
    chat_id = message.chat.id

    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return await message.reply_text("This command only works in groups.")

    if not message.from_user or not await is_admin(chat_id, message.from_user.id):
        return await message.reply_text("Only admins can start tag-all.")

    if chat_id in ACTIVE_TAG_CHATS:
        return await message.reply_text(
            "Tagging is already running. Use /stop or /cancel to stop it."
        )

    if message.reply_to_message:
        custom_text = (
            message.reply_to_message.text
            or message.reply_to_message.caption
            or ""
        ).strip()
    else:
        parts = message.text.split(None, 1)
        custom_text = parts[1].strip() if len(parts) > 1 else ""

    ACTIVE_TAG_CHATS.add(chat_id)
    seen_ids = set()
    mentions = []
    total_tagged = 0

    # Include the command sender so you are also mentioned
    seen_ids.add(message.from_user.id)
    mentions.append(format_mention(message.from_user))
    total_tagged += 1

    # Clean fancy header
    if custom_text:
        header = f"✦ <b>{html.escape(custom_text)}</b> ✦\n\n"
    else:
        header = "✦ <b>ᴍᴇɴᴛɪᴏɴ ᴀʟʟ</b> ✦\n\n"

    try:
        async for member in client.get_chat_members(chat_id):
            if chat_id not in ACTIVE_TAG_CHATS:
                break

            user = member.user
            if not user or user.is_bot or user.is_deleted or user.id in seen_ids:
                continue

            seen_ids.add(user.id)
            mentions.append(format_mention(user))
            total_tagged += 1

            # 5 clean clickable names per message inside a blockquote
            if len(mentions) == 5:
                body = "\n".join(f"• {m}" for m in mentions)
                msg_text = f"<blockquote>{header}{body}</blockquote>"
                try:
                    await client.send_message(
                        chat_id,
                        msg_text,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=True,
                    )
                except FloodWait as e:
                    await asyncio.sleep(e.value)
                except Exception:
                    pass
                mentions = []
                await asyncio.sleep(2.5)

        if mentions and chat_id in ACTIVE_TAG_CHATS:
            body = "\n".join(f"• {m}" for m in mentions)
            msg_text = f"<blockquote>{header}{body}</blockquote>"
            try:
                await client.send_message(
                    chat_id,
                    msg_text,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            except Exception:
                pass

        if chat_id in ACTIVE_TAG_CHATS:
            await client.send_message(
                chat_id,
                f"<blockquote>✦ <b>ᴅᴏɴᴇ</b> • ᴛᴏᴛᴀʟ: <b>{total_tagged}</b></blockquote>",
                parse_mode=ParseMode.HTML,
            )
    finally:
        ACTIVE_TAG_CHATS.discard(chat_id)


@app.on_message(
    filters.command(["stop", "cancel", "stoptag", "tagoff"], prefixes=["/", "."])
    & filters.group
    & ~BANNED_USERS
)
async def stop_tag_all(client, message: Message):
    chat_id = message.chat.id

    if not message.from_user or not await is_admin(chat_id, message.from_user.id):
        return await message.reply_text("Only admins can stop tagging.")

    if chat_id not in ACTIVE_TAG_CHATS:
        return await message.reply_text("No tagging is active in this group.")

    ACTIVE_TAG_CHATS.discard(chat_id)
    await message.reply_text(
        "<blockquote>✦ <b>ᴛᴀɢɢɪɴɢ sᴛᴏᴘᴘᴇᴅ</b></blockquote>",
        parse_mode=ParseMode.HTML,
    )
