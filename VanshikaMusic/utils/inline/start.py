# -----------------------------------------------
# 🔸 VanshikaMusic Project
# 🔹 Developed & Maintained by: Rohan (https://github.com/Mysteriousbots)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import inspect
import random

from pyrogram.enums import ButtonStyle
from pyrogram.types import InlineKeyboardButton

import config
from VanshikaMusic import app

COLOR_STYLES = [
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
    ButtonStyle.DEFAULT,
]

_ADD_EMOJIS = [
    "5202087689112790102",
    "4911656069207426158",
    "5933916705800588619",
    "5118454879039259395",
]
_OWNER_EMOJIS = [
    "5116116063188157350",
    "5929319480181132085",
    "5926991217064676693",
]
_SUPPORT_EMOJIS = [
    "5463298868387012237",
    "5933723668495470258",
    "5294472504369239460",
]
_CHANNEL_EMOJIS = [
    "5958472661624426340",
    "5116380246626534280",
    "5206587423269593472",
]
_SOURCE_EMOJIS = [
    "5926907555396718571",
    "5116414868357907335",
    "5134202243486057363",
]
_HELP_EMOJIS = [
    "5219834485389927168",
    "5933749305155260825",
    "5226731292334235524",
    "5172834782823842584",
]
_GAMES_EMOJIS = [
    "5219834485389927168",
    "5933749305155260825",
    "5172834782823842584",
]

_SUPPORTS_ICON = (
    "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton.__init__).parameters
)


def auto_color():
    return random.choice(COLOR_STYLES)


def _pick(pool):
    return random.choice(pool)


def _btn(text, emoji_id=None, **kwargs):
    if _SUPPORTS_ICON and emoji_id:
        kwargs["icon_custom_emoji_id"] = str(emoji_id)
    return InlineKeyboardButton(text=text, **kwargs)


def _source_url():
    repo = getattr(config, "UPSTREAM_REPO", "") or ""
    if isinstance(repo, str) and repo.startswith(("http://", "https://")):
        return repo
    return config.SUPPORT_CHANNEL


def start_panel(_):
    buttons = [
        [
            _btn(
                text=_["S_B_1"],
                emoji_id=_pick(_ADD_EMOJIS),
                url=f"https://t.me/{app.username}?startgroup=true",
                style=auto_color(),
            ),
            _btn(
                text=_["S_B_2"],
                emoji_id=_pick(_SUPPORT_EMOJIS),
                url=config.SUPPORT_GROUP,
                style=auto_color(),
            ),
        ],
    ]
    return buttons


def private_panel(_):
    buttons = [
        [
            _btn(
                text=_["S_B_3"],
                emoji_id=_pick(_ADD_EMOJIS),
                url=f"https://t.me/{app.username}?startgroup=true",
                style=auto_color(),
            )
        ],
        [
            _btn(
                text=_["S_B_5"],
                emoji_id=_pick(_OWNER_EMOJIS),
                user_id=config.OWNER_ID,
                style=auto_color(),
            ),
            _btn(
                text=_["S_B_2"],
                emoji_id=_pick(_SUPPORT_EMOJIS),
                url=config.SUPPORT_GROUP,
                style=auto_color(),
            ),
        ],
        [
            _btn(
                text=_["S_B_6"],
                emoji_id=_pick(_CHANNEL_EMOJIS),
                url=config.SUPPORT_CHANNEL,
                style=auto_color(),
            )
        ],
        [
            _btn(
                text="ɢᴀᴍᴇꜱ",
                emoji_id=_pick(_GAMES_EMOJIS),
                callback_data="games_menu_panel",
                style=auto_color(),
            ),
            _btn(
                text=_["S_B_4"],
                emoji_id=_pick(_HELP_EMOJIS),
                callback_data="settings_back_helper",
                style=auto_color(),
            ),
        ],
    ]
    return buttons


def games_menu_panel():
    return [
        [
            _btn(
                text="ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ",
                emoji_id=_pick(_GAMES_EMOJIS),
                callback_data="game_ttt_cmds",
                style=auto_color(),
            ),
            _btn(
                text="ᴍᴏʀᴇ ɢᴀᴍᴇꜱ",
                emoji_id=_pick(_HELP_EMOJIS),
                callback_data="game_more_soon",
                style=auto_color(),
            ),
        ],
        [
            _btn(
                text="ʙᴀᴄᴋ",
                emoji_id=_pick(_SOURCE_EMOJIS),
                callback_data="start_back_panel",
                style=auto_color(),
            ),
        ],
    ]


def tictactoe_cmds_panel():
    return [
        [
            _btn(
                text="/ᴛᴛᴛ",
                emoji_id=_pick(_GAMES_EMOJIS),
                callback_data="ttt_cmd_info:ttt",
                style=auto_color(),
            ),
            _btn(
                text="/ᴊᴏɪɴ",
                emoji_id=_pick(_ADD_EMOJIS),
                callback_data="ttt_cmd_info:join",
                style=auto_color(),
            ),
        ],
        [
            _btn(
                text="/ᴄᴀɴᴄᴇʟ",
                emoji_id=_pick(_SUPPORT_EMOJIS),
                callback_data="ttt_cmd_info:cancel",
                style=auto_color(),
            ),
            _btn(
                text="/ʙᴏᴀʀᴅ",
                emoji_id=_pick(_HELP_EMOJIS),
                callback_data="ttt_cmd_info:board",
                style=auto_color(),
            ),
        ],
        [
            _btn(
                text="ʙᴀᴄᴋ ᴛᴏ ɢᴀᴍᴇꜱ",
                emoji_id=_pick(_SOURCE_EMOJIS),
                callback_data="games_menu_panel",
                style=auto_color(),
            ),
        ],
    ]
