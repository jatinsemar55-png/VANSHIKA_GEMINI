import os
import time
from pyrogram import filters
from pyrogram.types import Message
from VanshikaMusic import app

try:
    from google import genai
    from google.genai import types
except Exception:
    genai = None
    types = None

GEMINI_API_KEY = (
    os.environ.get("GEMINI_API_KEY")
    or os.environ.get("GOOGLE_API_KEY")
    or ""
).strip()

COOLDOWN_SEC = 15
_LAST_USED = {}


def _build_prompt(raw: str) -> str:
    clean = raw.strip()
    if len(clean) == 1:
        return f"Aesthetic glowing 3D letter {clean.upper()} wallpaper, dark background, clean lighting"
    return clean


def _generate_image_sync(prompt: str) -> bytes:
    if genai is None or types is None:
        raise RuntimeError("google-genai package install nahi hai")
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY missing")

    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_images(
        model="imagen-3.0-generate-002",
        prompt=prompt,
        config=types.GenerateImagesConfig(
            number_of_images=1,
            output_mime_type="image/jpeg",
        ),
    )
    generated = response.generated_images or []
    if not generated:
        raise RuntimeError("Empty image response")
    return generated[0].image.image_bytes


@app.on_message(filters.command(["img", "draw"]) & filters.group)
async def img_cmd(_, message: Message):
    user = message.from_user
    if not user:
        return

    now = int(time.time())
    last = _LAST_USED.get(user.id, 0)
    if now - last < COOLDOWN_SEC:
        return await message.reply_text(f"⏳ {COOLDOWN_SEC - (now - last)}s ʀᴜᴋᴏ।")

    if len(message.command) < 2:
        return await message.reply_text("📌 ᴜꜱᴀɢᴇ: `/img train` ya `/img b`")

    raw_query = " ".join(message.command[1:]).strip()
    prompt = _build_prompt(raw_query)
    wait = await message.reply_text(f"🎨 **{raw_query}** ʙᴀɴ ʀᴀʜᴀ ʜᴀɪ...")

    try:
        import asyncio
        img_bytes = await asyncio.to_thread(_generate_image_sync, prompt)
        _LAST_USED[user.id] = now
        await message.reply_photo(photo=img_bytes, caption=f"🖼️ **{raw_query}**")
        await wait.delete()
    except Exception as e:
        await wait.edit_text(f"❌ `{type(e).__name__}`: {e}")
