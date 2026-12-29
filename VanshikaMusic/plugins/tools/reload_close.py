import asyncio
import time
from pyrogram import filters
from pyrogram.enums import ChatMembersFilter
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import BANNED_USERS
from VanshikaMusic import app
from VanshikaMusic.misc import db
from VanshikaMusic.utils.database import get_authuser_names
from VanshikaMusic.utils.formatters import alpha_to_int

RELOAD_COOLDOWN = 120
_last_reload_time = {}


@app.on_message(
    filters.command(["reload", "admincache"]) & filters.group & ~BANNED_USERS,
    group=-1,
)
async def reload_admin_cache(client, message: Message):
    chat_id = message.chat.id
    user_mention = message.from_user.mention if message.from_user else "Unknown"

    # यूज़र का /reload मैसेज डिलीट करो
    try:
        await message.delete()
    except Exception:
        pass

    now = time.time()
    last_time = _last_reload_time.get(chat_id, 0)
    remaining = int(RELOAD_COOLDOWN - (now - last_time))

    # 2 मिनट बाकी हैं तो बचे हुए सेकंड बताओ
    if remaining > 0:
        wait_msg = await client.send_message(
            chat_id=chat_id,
            text=f"⏳ **Please wait `{remaining}` seconds** before using `/reload` again.",
        )
        await asyncio.sleep(8)
        try:
            await wait_msg.delete()
        except Exception:
            pass
        return

    status = await client.send_message(chat_id, "🔄 **Reloading admin list...**")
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
        _last_reload_time[chat_id] = time.time()

        buttons = InlineKeyboardMarkup(
            [[InlineKeyboardButton(text="🗑 Close", callback_data="close")]]
        )
        await status.edit_text(
            f"✅ **Successfully Reloaded!**\n\n"
            f"👥 **Admins & Auth Users:** `{len(admin_list)}`\n"
            f"👤 **Reloaded by:** {user_mention}\n"
            f"⏳ **Next reload after:** `2 minutes`",
            reply_markup=buttons,
        )
    except Exception as e:
        await status.edit_text(f"❌ **Reload failed:** `{e}`")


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
