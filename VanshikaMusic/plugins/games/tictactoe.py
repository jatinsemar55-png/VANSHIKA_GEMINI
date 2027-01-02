import os
import uuid
from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from VanshikaMusic import app
from VanshikaMusic.core.mongo import mongodb

try:
    import config
    raw_owner = getattr(config, "OWNER_ID", None)
    if isinstance(raw_owner, (list, set, tuple)):
        OWNER_IDS = {int(x) for x in raw_owner if str(x).isdigit()}
    elif raw_owner is not None and str(raw_owner).isdigit():
        OWNER_IDS = {int(raw_owner)}
    else:
        OWNER_IDS = set()
except Exception:
    OWNER_IDS = set()

_env_owner = os.environ.get("OWNER_ID", "").strip()
if _env_owner.isdigit():
    OWNER_IDS.add(int(_env_owner))

STEAL_AMOUNT = 50
COINS_COL = mongodb.game_coins
GAMES = {}

WIN_LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]


def _is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


async def _ensure_user(user_id: int, name: str):
    doc = await COINS_COL.find_one({"_id": user_id}) or {}
    updates = {}
    if name and doc.get("name") != name:
        updates["name"] = name
    if "coins" not in doc:
        updates["coins"] = 0
    if _is_owner(user_id) and not doc.get("unlimited"):
        updates["unlimited"] = True
    if updates:
        await COINS_COL.update_one({"_id": user_id}, {"$set": updates}, upsert=True)
        doc = await COINS_COL.find_one({"_id": user_id}) or {}
    return doc


async def _transfer_steal(winner_id: int, winner_name: str, loser_id: int, loser_name: str):
    w_doc = await _ensure_user(winner_id, winner_name)
    l_doc = await _ensure_user(loser_id, loser_name)

    if _is_owner(loser_id):
        stolen = 0
    else:
        loser_bal = int(l_doc.get("coins", 0))
        stolen = min(STEAL_AMOUNT, loser_bal)
        if stolen > 0:
            await COINS_COL.update_one(
                {"_id": loser_id},
                {"$set": {"name": loser_name, "coins": loser_bal - stolen}},
                upsert=True,
            )

    if _is_owner(winner_id):
        winner_bal_txt = "∞ (ᴏᴡɴᴇʀ)"
    else:
        new_w_bal = int(w_doc.get("coins", 0)) + stolen
        await COINS_COL.update_one(
            {"_id": winner_id},
            {"$set": {"name": winner_name, "coins": new_w_bal}},
            upsert=True,
        )
        winner_bal_txt = str(new_w_bal)

    loser_bal_txt = "∞ (ᴏᴡɴᴇʀ)" if _is_owner(loser_id) else str(max(0, int(l_doc.get("coins", 0)) - stolen))
    return stolen, winner_bal_txt, loser_bal_txt


def _lobby_kb(gid: str):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ ᴊᴏɪɴ ᴍᴀᴛᴄʜ", callback_data=f"xo_join:{gid}")],
        [InlineKeyboardButton("✖ ᴄᴀɴᴄᴇʟ", callback_data=f"xo_cancel:{gid}")],
    ])


def _board_kb(gid: str, board: list[str]):
    rows = []
    for r in range(3):
        row = []
        for c in range(3):
            idx = r * 3 + c
            val = board[idx]
            text = "❌" if val == "X" else ("⭕" if val == "O" else " ")
            data = "xo_noop" if val != "" else f"xo_move:{gid}:{idx}"
            row.append(InlineKeyboardButton(text, callback_data=data))
        rows.append(row)
    rows.append([InlineKeyboardButton("🛑 ᴄᴀɴᴄᴇʟ ᴍᴀᴛᴄʜ", callback_data=f"xo_cancel:{gid}")])
    return InlineKeyboardMarkup(rows)


def _end_kb():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🏆 ᴄᴏɴɢʀᴀᴛᴜʟᴀᴛɪᴏɴꜱ", callback_data="xo_noop"),
            InlineKeyboardButton("🎵 ɢᴇᴍɪɴɪ ᴍᴜꜱɪᴄ", callback_data="xo_noop"),
        ]
    ])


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
        f"🎵 **ɢᴇᴍɪɴɪ ᴍᴜꜱɪᴄ • ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ**\n"
        f"❌ ᴘ1: **{p1.first_name}**\n"
        f"⭕ ᴘ2: *ᴡᴀɪᴛɪɴɢ...*\n\n"
        f"ᴊᴏɪɴ ᴍᴀᴛᴄʜ ᴅᴀʙᴀᴏ ᴛᴀʙʜɪ ɢᴀᴍᴇ ꜱʜᴜʀᴜ ʜᴏɢᴀ।"
    )
    await message.reply_text(text, reply_markup=_lobby_kb(gid))


@app.on_callback_query(filters.regex(r"^xo_join:([a-z0-9]+)$"))
async def xo_join(_, cq: CallbackQuery):
    gid = cq.matches[0].group(1)
    g = GAMES.get(gid)
    if not g or g["done"]:
        return await cq.answer("ᴍᴀᴛᴄʜ ᴋʜᴀᴛᴍ ʜᴏ ᴄʜᴜᴋᴀ ʜᴀɪ।", show_alert=True)

    user = cq.from_user
    if user.id == g["x_id"]:
        return await cq.answer("ᴛᴜᴍ ᴘᴇʜʟᴇ ꜱᴇ ❌ ᴘ1 ʜᴏ।", show_alert=True)
    if g["o_id"] is not None:
        return await cq.answer("ᴍᴀᴛᴄʜ ꜰᴜʟʟ ʜᴀɪ।", show_alert=True)

    g["o_id"] = user.id
    g["o_name"] = user.first_name
    g["started"] = True

    text = (
        f"🎵 **ɢᴇᴍɪɴɪ ᴍᴜꜱɪᴄ • ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ**\n"
        f"❌ {g['x_name']}  vs  ⭕ {g['o_name']}\n"
        f"ᴛᴜʀɴ: ❌ **{g['x_name']}**"
    )
    await cq.answer("ᴊᴏɪɴᴇᴅ!")
    await cq.message.edit_text(text, reply_markup=_board_kb(gid, g["board"]))


@app.on_callback_query(filters.regex(r"^xo_cancel:([a-z0-9]+)$"))
async def xo_cancel(_, cq: CallbackQuery):
    gid = cq.matches[0].group(1)
    g = GAMES.get(gid)
    if not g or g["done"]:
        return await cq.answer("ᴍᴀᴛᴄʜ ᴘᴇʜʟᴇ ʜɪ ʙᴀɴᴅ ʜᴀɪ।", show_alert=True)

    uid = cq.from_user.id
    if uid not in (g["x_id"], g["o_id"]) and not _is_owner(uid):
        return await cq.answer("ꜱɪʀꜰ ᴘʟᴀʏᴇʀꜱ ᴄᴀɴᴄᴇʟ ᴋᴀʀ ꜱᴀᴋᴛᴇ ʜᴀɪɴ।", show_alert=True)

    g["done"] = True
    GAMES.pop(gid, None)
    await cq.answer("ᴄᴀɴᴄᴇʟʟᴇᴅ!")
    await cq.message.edit_text(
        f"🛑 **ᴍᴀᴛᴄʜ ᴄᴀɴᴄᴇʟʟᴇᴅ** — {cq.from_user.first_name}",
        reply_markup=_end_kb(),
    )


@app.on_callback_query(filters.regex(r"^xo_noop$"))
async def xo_noop(_, cq: CallbackQuery):
    await cq.answer()


@app.on_callback_query(filters.regex(r"^xo_move:([a-z0-9]+):([0-8])$"))
async def xo_move(_, cq: CallbackQuery):
    gid, idx_s = cq.matches[0].group(1), cq.matches[0].group(2)
    idx = int(idx_s)
    g = GAMES.get(gid)
    if not g or g["done"] or not g["started"]:
        return await cq.answer("ᴍᴀᴛᴄʜ ᴋʜᴀᴛᴍ ʜᴏ ᴄʜᴜᴋᴀ ʜᴀɪ।", show_alert=True)

    user = cq.from_user
    mark = "X" if user.id == g["x_id"] else ("O" if user.id == g["o_id"] else None)
    if not mark:
        return await cq.answer("ʏᴇʜ ᴍᴀᴛᴄʜ ᴛᴜᴍʜᴀʀᴀ ɴᴀʜɪ ʜᴀɪ।", show_alert=True)
    if mark != g["turn"]:
        return await cq.answer("ᴀʙʜɪ ᴛᴜᴍʜᴀʀɪ ᴛᴜʀɴ ɴᴀʜɪ ʜᴀɪ!", show_alert=True)
    if g["board"][idx]:
        return await cq.answer("ʏᴇʜ ʙᴏx ʙʜᴀʀᴀ ʜᴀɪ।", show_alert=True)

    g["board"][idx] = mark
    winner = _check_winner(g["board"])

    if winner in ("X", "O"):
        g["done"] = True
        GAMES.pop(gid, None)

        if winner == "X":
            w_id, w_name = g["x_id"], g["x_name"]
            l_id, l_name = g["o_id"], g["o_name"]
            symbol = "❌"
        else:
            w_id, w_name = g["o_id"], g["o_name"]
            l_id, l_name = g["x_id"], g["x_name"]
            symbol = "⭕"

        stolen, w_bal, l_bal = await _transfer_steal(w_id, w_name, l_id, l_name)

        text = (
            f"🎵 **ɢᴇᴍɪɴɪ ᴍᴜꜱɪᴄ • ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ**\n"
            f"❌ {g['x_name']}  vs  ⭕ {g['o_name']}\n\n"
            f"🎉 **ᴄᴏɴɢʀᴀᴛᴜʟᴀᴛɪᴏɴꜱ! ʏᴏᴜ ᴀʀᴇ ᴡɪɴɴᴇʀ!**\n"
            f"{symbol} **{w_name}**  •  **+{stolen} ᴄᴏɪɴꜱ** (ꜱᴛᴏʟᴇɴ ꜰʀᴏᴍ {l_name})\n"
            f"💰 {w_name}: **{w_bal}**  |  💸 {l_name}: **{l_bal}**"
        )
        await cq.message.edit_text(text, reply_markup=_end_kb())
        return

    if winner == "DRAW":
        g["done"] = True
        GAMES.pop(gid, None)
        text = (
            f"🎵 **ɢᴇᴍɪɴɪ ᴍᴜꜱɪᴄ • ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ**\n"
            f"❌ {g['x_name']}  vs  ⭕ {g['o_name']}\n\n"
            f"🤝 **ᴍᴀᴛᴄʜ ᴅʀᴀᴡ!**"
        )
        await cq.message.edit_text(text, reply_markup=_end_kb())
        return

    g["turn"] = "O" if mark == "X" else "X"
    next_name = g["o_name"] if g["turn"] == "O" else g["x_name"]
    next_sym = "⭕" if g["turn"] == "O" else "❌"
    text = (
        f"🎵 **ɢᴇᴍɪɴɪ ᴍᴜꜱɪᴄ • ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ**\n"
        f"❌ {g['x_name']}  vs  ⭕ {g['o_name']}\n"
        f"ᴛᴜʀɴ: {next_sym} **{next_name}**"
    )
    await cq.message.edit_text(text, reply_markup=_board_kb(gid, g["board"]))
