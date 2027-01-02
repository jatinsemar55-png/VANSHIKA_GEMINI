import asyncio
import io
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

IGNORED_COMMANDS = {
    "start", "help", "ping", "settings", "reload", "reboot",
    "play", "vplay", "cplay", "pause", "resume", "skip", "stop", "end",
    "queue", "loop", "seek", "shuffle", "auth", "unauth", "authusers",
    "bal", "coins", "give", "addcoins", "send", "pay",
    "protect", "shield", "rob", "steal", "kill", "attack",
    "rank", "leaderboard", "topcoins", "img", "draw", "imagine",
}

IMAGEN_MODELS = [
    "imagen-4.0-generate-001",
    "imagen-4.0-fast-generate-001",
    "imagen-3.0-generate-002",
]

GEMINI_IMAGE_MODELS = [
    "gemini-2.5-flash-image",
    "gemini-2.0-flash-preview-image-generation",
]


def _build_prompt(raw: str) -> str:
    clean = raw.strip()
    if len(clean) == 1:
        return (
            f"YouTube thumbnail style, glowing aesthetic 3D letter {clean.upper()}, "
            f"dark background, high contrast, crisp lighting"
        )
    return (
        f"YouTube thumbnail style, {clean}, vibrant lighting, "
        f"high contrast, sharp details, no watermarks"
    )


def _extract_gemini_image_bytes(response) -> bytes | None:
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            data = getattr(inline, "data", None) if inline else None
            if data:
                if isinstance(data, bytes):
                    return data
                if isinstance(data, str):
                    import base64
                    return base64.b64decode(data)
    return None


def _generate_image_sync(prompt: str) -> bytes:
    if genai is None or types is None:
        raise RuntimeError("google-genai package install nahi hai")
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY missing")

    client = genai.Client(api_key=GEMINI_API_KEY)
    errors = []

    # 1) Imagen models try karo
    for model_name in IMAGEN_MODELS:
        try:
            response = client.models.generate_images(
                model=model_name,
                prompt=prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    output_mime_type="image/jpeg",
                    aspect_ratio="16:9",
                ),
            )
            generated = response.generated_images or []
            if generated and generated[0].image and generated[0].image.image_bytes:
                return generated[0].image.image_bytes
        except Exception as e:
            errors.append(f"{model_name}: {type(e).__name__}")

    # 2) Fallback: Gemini image generation models try karo
    for model_name in GEMINI_IMAGE_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE", "TEXT"],
                ),
            )
            img_bytes = _extract_gemini_image_bytes(response)
            if img_bytes:
                return img_bytes
        except Exception as e:
            errors.append(f"{model_name}: {type(e).__name__}")

    raise RuntimeError("Koi image model kaam nahi kiya -> " + " | ".join(errors[:4]))


async def _run_imagine(message: Message, raw_query: str):
    user = message.from_user
    if not user:
        return

    now = int(time.time())
    last = _LAST_USED.get(user.id, 0)
    if now - last < COOLDOWN_SEC:
        return await message.reply_text(f"⏳ {COOLDOWN_SEC - (now - last)}s ʀᴜᴋᴏ।")

    prompt = _build_prompt(raw_query)
    wait = await message.reply_text(f"🎨 **{raw_query}** ᴛʜᴜᴍʙɴᴀɪʟ/ᴘʜᴏᴛᴏ ʙᴀɴ ʀᴀʜᴀ ʜᴀɪ...")

    try:
        img_bytes = await asyncio.to_thread(_generate_image_sync, prompt)
        _LAST_USED[user.id] = now
        bio = io.BytesIO(img_bytes)
        bio.name = "imagine.jpg"
        await message.reply_photo(photo=bio, caption=f"🖼️ **{raw_query}**")
        await wait.delete()
    except Exception as e:
        await wait.edit_text(f"❌ `{type(e).__name__}`: {e}")


@app.on_message(filters.command(["img", "draw", "imagine"]) & filters.group)
async def img_cmd(_, message: Message):
    if len(message.command) < 2:
        return await message.reply_text("📌 ᴜꜱᴀɢᴇ: `/img cat` ya `/train`")
    raw_query = " ".join(message.command[1:]).strip()
    await _run_imagine(message, raw_query)


@app.on_message(filters.text & filters.group & filters.regex(r"^/([A-Za-z0-9_]+)(?:@\w+)?(?:\s+(.*))?$"))
async def dynamic_slash_img(_, message: Message):
    text = (message.text or "").strip()
    first_token = text.split()[0][1:].split("@")[0].lower()
    if first_token in IGNORED_COMMANDS:
        return

    extra = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""
    raw_query = f"{first_token} {extra}".strip()
    await _run_imagine(message, raw_query)
