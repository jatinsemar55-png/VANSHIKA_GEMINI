from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup

from VanshikaMusic import app
from utils.inline.start import games_menu_panel, tictactoe_cmds_panel


@app.on_callback_query(filters.regex(r"^games_menu_panel$"))
async def games_menu_cb(_, query: CallbackQuery):
    text = (
        "🎮 **ɢᴀᴍᴇꜱ ᴍᴇɴᴜ**\n\n"
        "• **ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ** — 2-ᴘʟᴀʏᴇʀ ɢʀᴏᴜᴘ ɢᴀᴍᴇ\n"
        "• **ᴍᴏʀᴇ ɢᴀᴍᴇꜱ** — ꜱᴏᴏɴ"
    )
    await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(games_menu_panel()))
    await query.answer()


@app.on_callback_query(filters.regex(r"^game_ttt_cmds$"))
async def ttt_cmds_cb(_, query: CallbackQuery):
    text = (
        "❌⭕ **ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴄᴏᴍᴍᴀɴᴅꜱ**\n\n"
        "• `/ttt` — ꜱᴛᴀʀᴛ ᴀ ɴᴇᴡ ɢᴀᴍᴇ\n"
        "• `/join` — ᴊᴏɪɴ ᴛʜᴇ ᴍᴀᴛᴄʜ\n"
        "• `/cancel` — ᴄᴀɴᴄᴇʟ ᴄᴜʀʀᴇɴᴛ ɢᴀᴍᴇ\n"
        "• `/board` — ꜱʜᴏᴡ ʙᴏᴀʀᴅ"
    )
    await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(tictactoe_cmds_panel()))
    await query.answer()


@app.on_callback_query(filters.regex(r"^ttt_cmd_info:(.+)$"))
async def ttt_cmd_alert(_, query: CallbackQuery):
    cmd = query.matches[0].group(1)
    await query.answer(f"Group mein /{cmd} likho!", show_alert=True)


@app.on_callback_query(filters.regex(r"^game_more_soon$"))
async def more_games_alert(_, query: CallbackQuery):
    await query.answer("Aur games jald hi add honge!", show_alert=True)
