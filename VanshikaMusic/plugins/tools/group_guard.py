import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import (
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from VanshikaMusic import app
from config import BANNED_USERS
from .card_engine import build_card, display_name, format_username, user_tag

WARNS: dict[tuple[int, int], int] = {}
ANTI_FORWARD: dict[int, bool] = {}


async def _is_admin(client, chat_id: int, user_id: int) -> bool:
    try:
        m = await client.get_chat_member(chat_id, user_id)
        return m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


async def _resolve_target(client, message: Message):
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user
    if len(message.command) > 1:
        raw = message.command[1].lstrip("@")
        try:
            return await client.get_users(int(raw) if raw.isdigit() else raw)
        except Exception:
            return None
    return None


def _warn_keyboard(chat_id: int, user_id: int, count: int):
    if count >= 3:
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton("Unban", callback_data=f"warn_unban:{chat_id}:{user_id}")]]
        )
    if count > 0:
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton("Remove Warn", callback_data=f"warn_rem:{chat_id}:{user_id}")]]
        )
    return None


@app.on_message(filters.command(["warn", "resetwarns"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def warn_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give @username / ID.")

    key = (message.chat.id, target.id)
    if message.command[0].lower() == "resetwarns":
        WARNS[key] = 0
        caption = (
            f"<blockquote><b>WARNS RESET</b>\n"
            f"• <b>GC :</b> {html.escape(display_name(message.chat))}\n"
            f"• <b>Admin :</b> {user_tag(message.from_user)}\n"
            f"• <b>User :</b> {user_tag(target)}</blockquote>"
        )
        card = await build_card(client, "WARNS RESET", message.from_user, target)
        return await client.send_photo(message.chat.id, card, caption=caption, parse_mode=ParseMode.HTML)

    count = WARNS.get(key, 0) + 1
    if count >= 3:
        WARNS[key] = 0
        await client.ban_chat_member(message.chat.id, target.id)
        title = "WARN 3/3"
    else:
        WARNS[key] = count
        title = f"WARN {count}/3"

    caption = (
        f"<blockquote><b>{title}</b>\n"
        f"• <b>GC :</b> {html.escape(display_name(message.chat))} (<code>{html.escape(format_username(message.chat))}</code>)\n"
        f"• <b>Admin :</b> {user_tag(message.from_user)}\n"
        f"• <b>User :</b> {user_tag(target)}\n"
        f"• <b>Count :</b> <code>{count}/3</code></blockquote>"
    )
    card = await build_card(client, title, message.from_user, target)
    kb = _warn_keyboard(message.chat.id, target.id, count)
    await client.send_photo(message.chat.id, card, caption=caption, parse_mode=ParseMode.HTML, reply_markup=kb)


@app.on_callback_query(filters.regex(r"^warn_rem:(-?\d+):(\d+)$"))
async def remove_warn_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin warn remove kar sakta hai.", show_alert=True)

    key = (chat_id, user_id)
    new_count = max(0, WARNS.get(key, 0) - 1)
    WARNS[key] = new_count

    target = await client.get_users(user_id)
    title = f"WARN REMOVED ({new_count}/3)"
    caption = (
        f"<blockquote><b>{title}</b>\n"
        f"• <b>GC :</b> {html.escape(display_name(cq.message.chat))}\n"
        f"• <b>Admin :</b> {user_tag(cq.from_user)}\n"
        f"• <b>User :</b> {user_tag(target)}\n"
        f"• <b>Count :</b> <code>{new_count}/3</code></blockquote>"
    )
    card = await build_card(client, title, cq.from_user, target)
    kb = _warn_keyboard(chat_id, user_id, new_count)
    await cq.answer(f"Warn removed! Ab {new_count}/3", show_alert=False)
    await client.send_photo(chat_id, card, caption=caption, parse_mode=ParseMode.HTML, reply_markup=kb)


@app.on_callback_query(filters.regex(r"^warn_unban:(-?\d+):(\d+)$"))
async def warn_unban_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin unban kar sakta hai.", show_alert=True)

    await client.unban_chat_member(chat_id, user_id)
    WARNS[(chat_id, user_id)] = 0
    await cq.answer("Unbanned!", show_alert=False)


@app.on_message(filters.command("mute", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def mute_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give @username / ID.")

    await client.restrict_chat_member(message.chat.id, target.id, ChatPermissions())
    caption = (
        f"<blockquote><b>MUTED</b>\n"
        f"• <b>GC :</b> {html.escape(display_name(message.chat))}\n"
        f"• <b>Admin :</b> {user_tag(message.from_user)}\n"
        f"• <b>User :</b> {user_tag(target)}</blockquote>"
    )
    card = await build_card(client, "MUTED", message.from_user, target)
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Unmute", callback_data=f"unmute:{message.chat.id}:{target.id}")]]
    )
    await client.send_photo(message.chat.id, card, caption=caption, parse_mode=ParseMode.HTML, reply_markup=kb)


@app.on_message(filters.command("unmute", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def unmute_cmd(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    target = await _resolve_target(client, message)
    if not target:
        return await message.reply_text("Reply to a user or give @username / ID.")

    perms = ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True)
    await client.restrict_chat_member(message.chat.id, target.id, perms)
    caption = (
        f"<blockquote><b>UNMUTED</b>\n"
        f"• <b>GC :</b> {html.escape(display_name(message.chat))}\n"
        f"• <b>Admin :</b> {user_tag(message.from_user)}\n"
        f"• <b>User :</b> {user_tag(target)}</blockquote>"
    )
    card = await build_card(client, "UNMUTED", message.from_user, target)
    await client.send_photo(message.chat.id, card, caption=caption, parse_mode=ParseMode.HTML)


@app.on_callback_query(filters.regex(r"^unmute:(-?\d+):(\d+)$"))
async def unmute_btn_cb(client, cq: CallbackQuery):
    chat_id, user_id = int(cq.matches[0].group(1)), int(cq.matches[0].group(2))
    if not cq.from_user or not await _is_admin(client, chat_id, cq.from_user.id):
        return await cq.answer("Sirf admin unmute kar sakta hai.", show_alert=True)
    perms = ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True)
    await client.restrict_chat_member(chat_id, user_id, perms)
    await cq.answer("Unmuted!", show_alert=False)
    target = await client.get_users(user_id)
    caption = (
        f"<blockquote><b>UNMUTED</b>\n"
        f"• <b>GC :</b> {html.escape(display_name(cq.message.chat))}\n"
        f"• <b>Admin :</b> {user_tag(cq.from_user)}\n"
        f"• <b>User :</b> {user_tag(target)}</blockquote>"
    )
    card = await build_card(client, "UNMUTED", cq.from_user, target)
    await client.send_photo(chat_id, card, caption=caption, parse_mode=ParseMode.HTML)


@app.on_message(filters.command("antiforward", prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def antiforward_toggle(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    state = not ANTI_FORWARD.get(message.chat.id, False)
    ANTI_FORWARD[message.chat.id] = state
    await message.reply_text(f"Anti-Forward {'ON' if state else 'OFF'}.")


@app.on_message(filters.forwarded & filters.group & ~BANNED_USERS)
async def antiforward_guard(client, message: Message):
    if not ANTI_FORWARD.get(message.chat.id) or not message.from_user:
        return
    if await _is_admin(client, message.chat.id, message.from_user.id):
        return
    try:
        await message.delete()
    except Exception:
        pass
    caption = (
        f"<blockquote><b>ANTI-FORWARD</b>\n"
        f"• <b>GC :</b> {html.escape(display_name(message.chat))}\n"
        f"• <b>User :</b> {user_tag(message.from_user)}</blockquote>"
    )
    card = await build_card(client, "ANTI-FORWARD", message.from_user)
    await client.send_photo(message.chat.id, card, caption=caption, parse_mode=ParseMode.HTML)


@app.on_message(filters.command(["pin", "unpin"], prefixes=["/", "."]) & filters.group & ~BANNED_USERS)
async def pin_no_card(client, message: Message):
    if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message:
        return await message.reply_text("Reply to a message.")
    if message.command[0].lower() == "pin":
        await message.reply_to_message.pin(disable_notification=True)
        await message.reply_text("Pinned.")
    else:
        await message.reply_to_message.unpin()
        await message.reply_text("Unpinned.")
