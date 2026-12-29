import asyncio
from pyrogram import filters
from pyrogram.enums import ChatMembersFilter
from pyrogram.types import CallbackQuery, Message

from config import BANNED_USERS
from VanshikaMusic import app
from VanshikaMusic.misc import db
from VanshikaMusic.utils.database import get_authuser_names
from VanshikaMusic.utils.decorators.admins import AdminActual
from VanshikaMusic.utils.formatters import alpha_to_int


@app.on_message(
    filters.command(["reload", "admincache"]) & filters.group & ~BANNED_USERS
)
@AdminActual
async def reload_admin_cache(client, message: Message):
    chat_id = message.chat.id
    status = await message.reply_text("🔄 Admin cache refresh ho raha hai...")
    try:
        admin_list = []
        async for m in app.get_chat_members(
            chat_id, filter=ChatMembersFilter.ADMINISTRATORS
        ):
            if m.user and not m.user.is_deleted:
                admin_list.append(m.user.id)

        auth_users = await get_authuser_names(chat_id)
        for user_id in auth_users:
            try:
                uid = await alpha_to_int(user_id)
                if uid not in admin_list:
                    admin_list.append(uid)
            except Exception:
                pass

        db[f"admin_{chat_id}"] = admin_list
        await status.edit_text("✅ Admin cache reload ho gaya (VC ko touch nahi kiya).")
    except Exception as e:
        await status.edit_text(f"❌ Reload error: `{e}`")


@app.on_callback_query(filters.regex(r"^close$") & ~BANNED_USERS)
async def close_callback(client, query: CallbackQuery):
    user = query.from_user
    mention = user.mention if user else "Unknown"
    msg = query.message

    try:
        await msg.delete()
    except Exception:
        pass

    notice = await client.send_message(
        chat_id=msg.chat.id,
        text=f"Closed by {mention}",
    )

    await asyncio.sleep(12)
    try:
        await notice.delete()
    except Exception:
        pass
