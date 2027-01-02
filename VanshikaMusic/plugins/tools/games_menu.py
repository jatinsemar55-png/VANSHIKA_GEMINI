from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup

from VanshikaMusic import app
from VanshikaMusic.utils.inline.start import games_menu_panel, tictactoe_cmds_panel


@app.on_callback_query(filters.regex(r"^games_menu_panel$"))
async def games_menu_cb(_, query: CallbackQuery):
    text = (
        "◈ <b>GAMES MODULE : [GROUP GAMES]</b>\n\n"
        "<blockquote>🎮 <b>AVAILABLE GAMES</b> :\n"
        "CHOOSE A GAME BUTTON BELOW.</blockquote>\n\n"
        "✦ <b>QUICK INFO :</b>\n"
        "• ❌⭕ : TIC-TAC-TOE (2 PLAYERS)\n"
        "• ᴍᴏʀᴇ ɢᴀᴍᴇꜱ : COMING SOON\n\n"
        "💫 <b>EXAMPLE :</b> TAP ❌⭕ TO VIEW COMMANDS"
    )
    await query.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(games_menu_panel()),
        parse_mode=ParseMode.HTML,
    )
    await query.answer()


@app.on_callback_query(filters.regex(r"^game_ttt_cmds$"))
async def ttt_cmds_cb(_, query: CallbackQuery):
    text = (
        "◈ <b>TIC-TAC-TOE MODULE : [2 PLAYERS]</b>\n\n"
        "<blockquote>❌⭕ <b>/ttt [REPLY / USER]</b> :\n"
        "START A NEW TIC-TAC-TOE MATCH.</blockquote>\n\n"
        "✦ <b>COMMANDS :</b>\n"
        "• /join : JOIN THE OPEN MATCH.\n"
        "• /cancel : CANCEL ACTIVE GAME.\n"
        "• /board : SHOW CURRENT BOARD.\n\n"
        "💫 <b>EXAMPLE :</b> /ttt @username"
    )
    await query.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(tictactoe_cmds_panel()),
        parse_mode=ParseMode.HTML,
    )
    await query.answer()


@app.on_callback_query(filters.regex(r"^game_more_soon$"))
async def more_games_alert(_, query: CallbackQuery):
    await query.answer("Aur games jald hi add honge!", show_alert=True)
