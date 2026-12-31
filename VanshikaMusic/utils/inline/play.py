import math
import random

from pyrogram.enums import ButtonStyle
from pyrogram.types import InlineKeyboardButton

from VanshikaMusic.utils.formatters import time_to_seconds

COLOR_STYLES = [
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
    ButtonStyle.DEFAULT,
]

EMOJI_ON = 5219899949281453881
EMOJI_OFF = 5222400230133081714
EMOJI_MUSIC = 5222472119295684375
EMOJI_MIC = 5258500422393415126
EMOJI_SPARKLE = 5222108309795908493
EMOJI_FIRE = 5222148368955877900
EMOJI_BOLT = 5219943216781995020
EMOJI_SNOW = 5219672809936006424
EMOJI_SKULL = 5357592447557848986
EMOJI_BOOM = 5219901967916084166

AUTOPLAY_CACHE = {}


def auto_color():
    return random.choice(COLOR_STYLES)


def set_autoplay_cache(chat_id: int, enabled: bool):
    AUTOPLAY_CACHE[int(chat_id)] = bool(enabled)


def get_autoplay_cache(chat_id: int) -> bool:
    return bool(AUTOPLAY_CACHE.get(int(chat_id), False))


def autoplay_inline_button(chat_id: int) -> InlineKeyboardButton:
    enabled = get_autoplay_cache(chat_id)
    return InlineKeyboardButton(
        text=" ᴀᴜᴛᴏᴘʟᴀʏ : ᴏɴ" if enabled else " ᴀᴜᴛᴏᴘʟᴀʏ : ᴏꜰꜰ",
        callback_data=f"autoplay_toggle|{chat_id}",
        style=ButtonStyle.SUCCESS if enabled else ButtonStyle.DANGER,
        icon_custom_emoji_id=EMOJI_ON if enabled else EMOJI_OFF,
    )


def track_markup(_, videoid, user_id, channel, fplay):
    return [
        [
            InlineKeyboardButton(
                text=_["P_B_1"],
                callback_data=f"MusicStream {videoid}|{user_id}|a|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_MIC,
            ),
            InlineKeyboardButton(
                text=_["P_B_2"],
                callback_data=f"MusicStream {videoid}|{user_id}|v|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_FIRE,
            ),
        ],
        [
            InlineKeyboardButton(
                text=_["CLOSE_BUTTON"],
                callback_data=f"forceclose {videoid}|{user_id}",
                style=ButtonStyle.DANGER,
                icon_custom_emoji_id=EMOJI_SKULL,
            )
        ],
    ]


def stream_markup_timer(_, chat_id, played, dur):
    played_sec = time_to_seconds(played)
    duration_sec = time_to_seconds(dur) or 1
    percentage = (played_sec / duration_sec) * 100
    umm = math.floor(percentage)

    if 0 < umm <= 10:
        bar = "♬—————————"
    elif 10 < umm < 20:
        bar = "—♬————————"
    elif 20 <= umm < 30:
        bar = "——♬———————"
    elif 30 <= umm < 40:
        bar = "———♬——————"
    elif 40 <= umm < 50:
        bar = "————♬—————"
    elif 50 <= umm < 60:
        bar = "—————♬————"
    elif 60 <= umm < 70:
        bar = "——————♬———"
    elif 70 <= umm < 80:
        bar = "———————♬——"
    elif 80 <= umm < 95:
        bar = "————————♬—"
    else:
        bar = "—————————♬"

    return [
        [
            InlineKeyboardButton(
                text=f"{played} {bar} {dur}",
                callback_data="GetTimer",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_MUSIC,
            )
        ],
        [
            InlineKeyboardButton(text="▷", callback_data=f"ADMIN Resume|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_BOLT),
            InlineKeyboardButton(text="II", callback_data=f"ADMIN Pause|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_SNOW),
            InlineKeyboardButton(text="↻", callback_data=f"ADMIN Replay|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_SPARKLE),
            InlineKeyboardButton(text="‣‣I", callback_data=f"ADMIN Skip|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_FIRE),
            InlineKeyboardButton(text="▢", callback_data=f"ADMIN Stop|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_SKULL),
        ],
        [
            autoplay_inline_button(chat_id),
        ],
        [
            InlineKeyboardButton(
                text=_["CLOSE_BUTTON"],
                callback_data="close",
                style=ButtonStyle.DANGER,
                icon_custom_emoji_id=EMOJI_SKULL,
            )
        ],
    ]


def stream_markup(_, chat_id):
    return [
        [
            InlineKeyboardButton(text="▷", callback_data=f"ADMIN Resume|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_BOLT),
            InlineKeyboardButton(text="II", callback_data=f"ADMIN Pause|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_SNOW),
            InlineKeyboardButton(text="↻", callback_data=f"ADMIN Replay|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_SPARKLE),
            InlineKeyboardButton(text="‣‣I", callback_data=f"ADMIN Skip|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_FIRE),
            InlineKeyboardButton(text="▢", callback_data=f"ADMIN Stop|{chat_id}", style=auto_color(), icon_custom_emoji_id=EMOJI_SKULL),
        ],
        [
            autoplay_inline_button(chat_id),
        ],
        [
            InlineKeyboardButton(
                text=_["CLOSE_BUTTON"],
                callback_data="close",
                style=ButtonStyle.DANGER,
                icon_custom_emoji_id=EMOJI_SKULL,
            )
        ],
    ]


def playlist_markup(_, videoid, user_id, ptype, channel, fplay):
    return [
        [
            InlineKeyboardButton(
                text=_["P_B_1"],
                callback_data=f"VanshikaPlaylists {videoid}|{user_id}|{ptype}|a|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_MIC,
            ),
            InlineKeyboardButton(
                text=_["P_B_2"],
                callback_data=f"VanshikaPlaylists {videoid}|{user_id}|{ptype}|v|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_FIRE,
            ),
        ],
        [
            InlineKeyboardButton(
                text=_["CLOSE_BUTTON"],
                callback_data=f"forceclose {videoid}|{user_id}",
                style=ButtonStyle.DANGER,
                icon_custom_emoji_id=EMOJI_SKULL,
            ),
        ],
    ]


def livestream_markup(_, videoid, user_id, mode, channel, fplay):
    return [
        [
            InlineKeyboardButton(
                text=_["P_B_3"],
                callback_data=f"LiveStream {videoid}|{user_id}|{mode}|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_BOOM,
            ),
        ],
        [
            InlineKeyboardButton(
                text=_["CLOSE_BUTTON"],
                callback_data=f"forceclose {videoid}|{user_id}",
                style=ButtonStyle.DANGER,
                icon_custom_emoji_id=EMOJI_SKULL,
            ),
        ],
    ]


def slider_markup(_, videoid, user_id, query, query_type, channel, fplay):
    query = f"{query[:20]}"
    return [
        [
            InlineKeyboardButton(
                text=_["P_B_1"],
                callback_data=f"MusicStream {videoid}|{user_id}|a|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_MIC,
            ),
            InlineKeyboardButton(
                text=_["P_B_2"],
                callback_data=f"MusicStream {videoid}|{user_id}|v|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_FIRE,
            ),
        ],
        [
            InlineKeyboardButton(
                text="◁",
                callback_data=f"slider B|{query_type}|{query}|{user_id}|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_SPARKLE,
            ),
            InlineKeyboardButton(
                text=_["CLOSE_BUTTON"],
                callback_data=f"forceclose {query}|{user_id}",
                style=ButtonStyle.DANGER,
                icon_custom_emoji_id=EMOJI_SKULL,
            ),
            InlineKeyboardButton(
                text="▷",
                callback_data=f"slider F|{query_type}|{query}|{user_id}|{channel}|{fplay}",
                style=auto_color(),
                icon_custom_emoji_id=EMOJI_SPARKLE,
            ),
        ],
    ]
