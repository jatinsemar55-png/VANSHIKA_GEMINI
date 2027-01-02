import uuid
from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from VanshikaMusic import app

GAMES = {}

WIN_LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]


def _lobby_kb(gid: str):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ ᴊᴏɪɴ ᴍᴀᴛᴄʜ", callback_data=f"xo_join:{gid}")],
        [InlineKeyboardButton("✖ ᴄᴀɴᴄᴇʟ", callback_data=f"xo_cancel:{gid}")],
    ])


def _board_kb(gid: str, board: list[str], locked: bool = False):
    rows = []
    for r in range(3):
        row = []
        for c in range(3):
            idx = r * 3 + c
            val = board[idx]
            text = "❌" if val == "X" else ("⭕" if val == "O" else "⬜")
            data = "xo_noop" if (locked or val != "") else f"xo_move:{gid}:{idx}"
            row.append(InlineKeyboardButton(text, callback_data=data))
        rows.append(row)
    if not locked:
        rows.append([InlineKeyboardButton("🛑 ᴄᴀɴᴄᴇʟ ᴍᴀᴛᴄʜ", callback_data=f"xo_cancel:{gid}")])
    return InlineKeyboardMarkup(rows)


def _check_winner(board: list[str]):
    for a, b, c in WIN_LINES:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    if all(board):
        return "DRAW"
    return None


@app.on_message(filters.command(["ttt", "xo", "tictactoe"]) & filters.group)
async def start_ttt(_, message: Message):
    p1 = message.from_user
    if not p1:
        return

    gid = uuid.uuid4().hex[:8]
    GAMES[gid] = {
        "board": [""] * 9,
        "x_id": p1.id,
        "x_name": p1.first_name,
        "o_id": None,
        "o_name": None,
        "turn": "X",
        "started": False,
        "done": False,
    }
    text = (
        f"🎮 **ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ʟᴏʙʙʏ**\n"
        f"❌ ᴘʟᴀʏᴇʀ 1: {p1.first_name}\n"
        f"⭕ ᴘʟᴀʏᴇʀ 2: *ɪɴᴛᴀᴢᴀᴀʀ ʜᴀɪ...*\n\n"
        f"ᴋᴏɪ ᴅᴜꜱʀᴀ ʙᴀɴᴅᴀ **ᴊᴏɪɴ ᴍᴀᴛᴄʜ** ᴅᴀʙᴀʏᴇ, ᴛᴀʙʜɪ ʙᴏᴀʀᴅ ᴋʜᴜʟᴇɢᴀ।"
    )
    await message.reply_text(text, reply_markup=_lobby_kb(gid))


@app.on_callback_query(filters.regex(r"^xo_join:([a-z0-9]+)$"))
async def xo_join(_, cq: CallbackQuery):
    gid = cq.matches[0].group(1)
    g = GAMES.get(gid)
    if not g or g["done"]:
        return await cq.answer("ʏᴇʜ ᴍᴀᴛᴄʜ ᴋʜᴀᴛᴍ ʏᴀ ᴄᴀɴᴄᴇʟ ʜᴏ ᴄʜᴜᴋᴀ ʜᴀɪ।", show_alert=True)

    user = cq.from_user
    if user.id == g["x_id"]:
        return await cq.answer("ᴛᴜᴍ ᴘᴇʜʟᴇ ꜱᴇ ❌ ᴘʟᴀʏᴇʀ 1 ʜᴏ।", show_alert=True)

    if g["o_id"] is not None:
        return await cq.answer("ɪꜱ ᴍᴀᴛᴄʜ ᴍᴇɪɴ ᴘᴇʜʟᴇ ꜱᴇ 2 ᴘʟᴀʏᴇʀꜱ ʜᴀɪɴ।", show_alert=True)

    g["o_id"] = user.id
    g["o_name"] = user.first_name
    g["started"] = True

    text = (
        f"🎮 **ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ꜱʜᴜʀᴜ!**\n"
        f"❌ {g['x_name']}  vs  ⭕ {g['o_name']}\n"
        f"ᴛᴜʀɴ: ❌ {g['x_name']}"
    )
    await cq.answer("ᴍᴀᴛᴄʜ ᴊᴏɪɴ ʜᴏ ɢᴀʏᴀ!")
    await cq.message.edit_text(text, reply_markup=_board_kb(gid, g["board"]))


@app.on_callback_query(filters.regex(r"^xo_cancel:([a-z0-9]+)$"))
async def xo_cancel(_, cq: CallbackQuery):
    gid = cq.matches[0].group(1)
    g = GAMES.get(gid)
    if not g or g["done"]:
        return await cq.answer("ʏᴇʜ ᴍᴀᴛᴄʜ ᴘᴇʜʟᴇ ʜɪ ʙᴀɴᴅ ʜᴏ ᴄʜᴜᴋᴀ ʜᴀɪ।", show_alert=True)

    uid = cq.from_user.id
    if uid not in (g["x_id"], g["o_id"]):
        return await cq.answer("ꜱɪʀꜰ ᴍᴀᴛᴄʜ ᴋᴇ ᴘʟᴀʏᴇʀꜱ ʜɪ ᴄᴀɴᴄᴇʟ ᴋᴀʀ ꜱᴀᴋᴛᴇ ʜᴀɪɴ।", show_alert=True)

    g["done"] = True
    GAMES.pop(gid, None)
    await cq.answer("ᴍᴀᴛᴄʜ ᴄᴀɴᴄᴇʟ ʜᴏ ɢᴀʏᴀ।")
    await cq.message.edit_text(f"🛑 **ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ ᴄᴀɴᴄᴇʟ** — {cq.from_user.first_name} ɴᴇ ᴍᴀᴛᴄʜ ʙᴀɴᴅ ᴋᴀʀ ᴅɪʏᴀ।")


@app.on_callback_query(filters.regex(r"^xo_noop$"))
async def xo_noop(_, cq: CallbackQuery):
    await cq.answer()


@app.on_callback_query(filters.regex(r"^xo_move:([a-z0-9]+):([0-8])$"))
async def xo_move(_, cq: CallbackQuery):
    gid, idx_s = cq.matches[0].group(1), cq.matches[0].group(2)
    idx = int(idx_s)
    g = GAMES.get(gid)
    if not g or g["done"] or not g["started"]:
        return await cq.answer("ʏᴇʜ ᴍᴀᴛᴄʜ ꜱʜᴜʀᴜ ɴᴀʜɪ ʜᴜᴀ ʏᴀ ᴋʜᴀᴛᴍ ʜᴏ ᴄʜᴜᴋᴀ ʜᴀɪ।", show_alert=True)

    user = cq.from_user
    mark = "X" if user.id == g["x_id"] else ("O" if user.id == g["o_id"] else None)
    if not mark:
        return await cq.answer("ʏᴇʜ ᴍᴀᴛᴄʜ ᴛᴜᴍʜᴀʀᴀ ɴᴀʜɪ ʜᴀɪ।", show_alert=True)
    if mark != g["turn"]:
        return await cq.answer("ᴀʙʜɪ ᴛᴜᴍʜᴀʀɪ ᴛᴜʀɴ ɴᴀʜɪ ʜᴀɪ!", show_alert=True)
    if g["board"][idx]:
        return await cq.answer("ʏᴇʜ ʙᴏx ᴘᴇʜʟᴇ ꜱᴇ ʙʜᴀʀᴀ ʜᴀɪ।", show_alert=True)

    g["board"][idx] = mark
    winner = _check_winner(g["board"])

    if winner in ("X", "O"):
        g["done"] = True
        w_name = g["x_name"] if winner == "X" else g["o_name"]
        symbol = "❌" if winner == "X" else "⭕"
        text = f"🏆 **ᴡɪɴɴᴇʀ!** {symbol} {w_name}\n❌ {g['x_name']}  vs  ⭕ {g['o_name']}"
        await cq.message.edit_text(text, reply_markup=_board_kb(gid, g["board"], locked=True))
        GAMES.pop(gid, None)
        return

    if winner == "DRAW":
        g["done"] = True
        text = f"🤝 **ᴅʀᴀᴡ!**\n❌ {g['x_name']}  vs  ⭕ {g['o_name']}"
        await cq.message.edit_text(text, reply_markup=_board_kb(gid, g["board"], locked=True))
        GAMES.pop(gid, None)
        return

    g["turn"] = "O" if mark == "X" else "X"
    next_name = g["o_name"] if g["turn"] == "O" else g["x_name"]
    next_sym = "⭕" if g["turn"] == "O" else "❌"
    text = (
        f"🎮 **ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ**\n"
        f"❌ {g['x_name']}  vs  ⭕ {g['o_name']}\n"
        f"ᴛᴜʀɴ: {next_sym} {next_name}"
    )
    await cq.message.edit_text(text, reply_markup=_board_kb(gid, g["board"]))
