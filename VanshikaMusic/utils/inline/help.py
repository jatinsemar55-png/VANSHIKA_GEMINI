# -----------------------------------------------
# 🔸 VanshikaMusic Project
# 🔹 Developed & Maintained by: Rohan (https://github.com/Mysteriousbots)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import inspect
import random
from typing import Union

from pyrogram.enums import ButtonStyle
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from VanshikaMusic import app

COLOR_STYLES = [
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
    ButtonStyle.DEFAULT,
]

_SUPPORTS_ICON = (
    "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton.__init__).parameters
)


def auto_color():
    return random.choice(COLOR_STYLES)


def _btn(text, emoji_id=None, **kwargs):
    if _SUPPORTS_ICON and emoji_id:
        kwargs["icon_custom_emoji_id"] = str(emoji_id)
    return InlineKeyboardButton(text=text, **kwargs)


def help_category_markup(_, START: Union[bool, int] = None):
    back_cb = "settings_back_helper" if START else "close"
    return InlineKeyboardMarkup(
        [
            [
                _btn(
                    text="MUSIC",
                    emoji_id="5222472119295684375",
                    callback_data="help_cat music",
                    style=ButtonStyle.SUCCESS,
                ),
                _btn(
                    text="MΛNΛGEMENT",
                    emoji_id="5116380246626534280",
                    callback_data="help_cat management",
                    style=ButtonStyle.PRIMARY,
                ),
            ],
            [
                _btn(
                    text="• BΛCK TO HOME •",
                    emoji_id="4904862405902730286" if START else "5122933683820430249",
                    callback_data=back_cb,
                    style=ButtonStyle.DANGER if not START else auto_color(),
                )
            ],
        ]
    )


def help_pannel(_, START: Union[bool, int] = None):
    back_row = [
        _btn(
            text="• BΛCK •",
            emoji_id="4904862405902730286",
            callback_data="help_cat menu",
            style=auto_color(),
        )
    ]
    upl = InlineKeyboardMarkup(
        [
            [
                _btn(
                    text=_["H_B_1"],
                    emoji_id="5116116063188157350",
                    callback_data="help_callback hb1",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_2"],
                    emoji_id="5084979757905347540",
                    callback_data="help_callback hb2",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_3"],
                    emoji_id="5116380246626534280",
                    callback_data="help_callback hb3",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_4"],
                    emoji_id="5116151848855667552",
                    callback_data="help_callback hb4",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_5"],
                    emoji_id="5125286720308249351",
                    callback_data="help_callback hb5",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_6"],
                    emoji_id="5118744200921219799",
                    callback_data="help_callback hb6",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_7"],
                    emoji_id="5116309444090661129",
                    callback_data="help_callback hb7",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_8"],
                    emoji_id="5134438483867206614",
                    callback_data="help_callback hb8",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_9"],
                    emoji_id="4904936030232117798",
                    callback_data="help_callback hb9",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_10"],
                    emoji_id="5121007227779416740",
                    callback_data="help_callback hb10",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_11"],
                    emoji_id="5172447776205702031",
                    callback_data="help_callback hb11",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_12"],
                    emoji_id="5084613633418199991",
                    callback_data="help_callback hb12",
                    style=auto_color(),
                ),
            ],
            [
                _btn(
                    text=_["H_B_13"],
                    emoji_id="5085022089103016925",
                    callback_data="help_callback hb13",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_14"],
                    emoji_id="5222472119295684375",
                    callback_data="help_callback hb14",
                    style=auto_color(),
                ),
                _btn(
                    text=_["H_B_15"],
                    emoji_id="5116414868357907335",
                    callback_data="help_callback hb15",
                    style=auto_color(),
                ),
            ],
            back_row,
        ]
    )
    return upl


def help_management_markup(_, START: Union[bool, int] = None):
    rows = [
        [
            _btn(text="• ACTION •", callback_data="mgmt_cat action", style=auto_color()),
            _btn(text="• ANTI-FLOOD •", callback_data="mgmt_cat antiflood", style=auto_color()),
            _btn(text="• APPROVAL •", callback_data="mgmt_cat approval", style=auto_color()),
        ],
        [
            _btn(text="• CHAT-GPT •", callback_data="mgmt_cat chatgpt", style=auto_color()),
            _btn(text="• GITHUB •", callback_data="mgmt_cat github", style=auto_color()),
            _btn(text="• GROUP •", callback_data="mgmt_cat group", style=auto_color()),
        ],
        [
            _btn(text="• HISTORY •", callback_data="mgmt_cat history", style=auto_color()),
            _btn(text="• BLACKLIST •", callback_data="mgmt_cat blacklist", style=auto_color()),
            _btn(text="• PURGE •", callback_data="mgmt_cat purge", style=auto_color()),
        ],
        [
            _btn(text="• STICKER •", callback_data="mgmt_cat sticker", style=auto_color()),
            _btn(text="• TAG-ALL •", callback_data="mgmt_cat tagall", style=auto_color()),
            _btn(text="• TOOLS •", callback_data="mgmt_cat tools", style=auto_color()),
        ],
        [
            _btn(text="• VC-TOOLS •", callback_data="mgmt_cat vctools", style=auto_color()),
            _btn(text="• LOCKS •", callback_data="mgmt_cat locks", style=auto_color()),
            _btn(text="• WHISPER •", callback_data="mgmt_cat whisper", style=auto_color()),
        ],
        [
            _btn(text="• NIGHT-MODE •", callback_data="mgmt_cat nightmode", style=auto_color()),
            _btn(text="• INFO •", callback_data="mgmt_cat info", style=auto_color()),
            _btn(text="• WELCOME •", callback_data="mgmt_cat welcome", style=auto_color()),
        ],
        [
            _btn(
                text="• BΛCK •",
                emoji_id="4904862405902730286",
                callback_data="help_cat menu",
                style=ButtonStyle.SUCCESS,
            )
        ],
    ]
    return InlineKeyboardMarkup(rows)


def help_back_markup(_):
    upl = InlineKeyboardMarkup(
        [
            [
                _btn(
                    text=_["BACK_BUTTON"],
                    emoji_id="4904862405902730286",
                    callback_data="settings_back_helper",
                    style=auto_color(),
                ),
            ]
        ]
    )
    return upl


def private_help_panel(_):
    buttons = [
        [
            _btn(
                text=_["S_B_4"],
                emoji_id="5172834782823842584",
                url=f"https://t.me/{app.username}?start=help",
                style=auto_color(),
            ),
        ],
    ]
    return buttons
