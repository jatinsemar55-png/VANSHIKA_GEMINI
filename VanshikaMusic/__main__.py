# -----------------------------------------------
# 🔸 VanshikaMusic Project
# 🔹 Developed & Maintained by: Ronak (https://github.com/Mysteriousbots)
# 💬 Telegram: @Oyeronak (https://t.me/Oyeronak)
# 📅 Copyright © 2026 – All Rights Reserved
#
# 📖 License:
# This source code is open for educational and non-commercial use ONLY.
# You are required to retain this credit in all copies or substantial portions of this file.
# Commercial use, redistribution, or removal of this notice is strictly prohibited
# without prior written permission from the author.
#
# ❤️ Made with dedication and love by @Oyeronak | Mysteriousbots
# -----------------------------------------------

import asyncio
import importlib

try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import idle
from pytgcalls.exceptions import NoActiveGroupCall

import config
from VanshikaMusic import LOGGER, app, userbot
from VanshikaMusic.core.call import Vanshika
from VanshikaMusic.misc import sudo
from VanshikaMusic.plugins import ALL_MODULES
from VanshikaMusic.utils.database import get_banned_users, get_gbanned
from config import BANNED_USERS


async def init():
    if (
        not config.STRING1
        and not config.STRING2
        and not config.STRING3
        and not config.STRING4
        and not config.STRING5
    ):
        LOGGER(__name__).error(
            "𝐒𝐭𝐫𝐢𝐧𝐠 𝐒𝐞𝐬𝐬𝐢𝐨𝐧 𝐍𝐨𝐭 𝐅𝐢𝐥𝐥𝐞𝐝, 𝐏𝐥𝐞𝐚𝐬𝐞 𝐅𝐢𝐥𝐥 𝐀 𝐏𝐲𝐫𝐨𝐠𝐫𝐚𝐦 V2 𝐒𝐞𝐬𝐬𝐢𝐨𝐧 🤬"
        )
        exit()
    await sudo()
    try:
        users = await get_gbanned()
        for user_id in users:
            BANNED_USERS.add(user_id)
        users = await get_banned_users()
        for user_id in users:
            BANNED_USERS.add(user_id)
    except Exception:
        pass
    await app.start()
    for all_module in ALL_MODULES:
        importlib.import_module("VanshikaMusic.plugins" + all_module)
    LOGGER("VanshikaMusic.plugins").info("𝐀𝐥𝐥 𝐅𝐞𝐚𝐭𝐮𝐫𝐞𝐬 𝐋𝐨𝐚𝐝𝐞𝐝 𝐁𝐚𝐛𝐲 🥳...")
    await userbot.start()
    await Vanshika.start()
    try:
        await Vanshika.stream_call("https://te.legra.ph/file/29f784eb49d230ab62e9e.mp4")
    except NoActiveGroupCall:
        LOGGER("VanshikaMusic").error(
            "𝐏𝐥𝐞𝐚𝐬𝐞 𝐓𝐮𝐫𝐧 𝐎𝐧 𝐓𝐡𝐞 𝐕𝐢𝐝𝐞𝐨𝐜𝐡𝐚𝐭 𝐎𝐟 𝐘𝐨𝐮𝐫 𝐋𝐨𝐠 𝐆𝐫𝐨𝐮𝐩/𝐂𝐡𝐚𝐧𝐧𝐞𝐥.\n\n𝐒𝐭𝐨𝐩𝐩𝐢𝐧𝐠 𝐁𝐨𝐭..."
        )
        exit()
    except Exception:
        pass
    await Vanshika.decorators()
    LOGGER("VanshikaMusic").info(
        "\n╔═════ஜ۩۞۩ஜ═════╗\n"
        "  ♨️ 𝗠𝗔𝗗𝗘 𝗕𝗬 𝗥𝗢𝗡𝗔𝗞 ♨️\n"
        "  ☠️ 𝗠𝗬𝗦𝗧𝗘𝗥𝗜𝗢𝗨𝗦 𝗕𝗢𝗧𝗦 ☠️\n"
        "╚═════ஜ۩۞۩ஜ═════╝"
    )
    await idle()
    await app.stop()
    await userbot.stop()
    LOGGER("VanshikaMusic").info(
        "\n╔═════ஜ۩۞۩ஜ═════╗\n"
        "  ♨️ 𝗠𝗔𝗗𝗘 𝗕𝗬 𝗥𝗢𝗡𝗔𝗞 ♨️\n"
        "  ☠️ 𝗠𝗬𝗦𝗧𝗘𝗥𝗜𝗢𝗨𝗦 𝗕𝗢𝗧𝗦 ☠️\n"
        "╚═════ஜ۩۞۩ஜ═════╝"
    )


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(init())
