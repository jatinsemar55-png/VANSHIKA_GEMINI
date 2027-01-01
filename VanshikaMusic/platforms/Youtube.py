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
import os
import re
from typing import Union
import yt_dlp
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message
from youtubesearchpython.__future__ import VideosSearch, Playlist
import aiohttp

# Primary + Backup APIs (pehle RiteshYT try karega, fail hone par ShrutiBots)
APIS = [
    {
        "name": "RiteshYT",
        "url": os.environ.get("RITESH_API_URL", "https://www.riteshyt.in").rstrip("/"),
        "key": os.environ.get("RITESH_API_KEY", "riteshfreebc99c783c5578a138b9d5aec"),
    },
    {
        "name": "ShrutiBots",
        "url": os.environ.get("SHRUTI_API_URL", "https://api.shrutibots.in").rstrip("/"),
        "key": os.environ.get("SHRUTI_API_KEY", "ShrutiBotsOWWGg7DMlKXVeQGZ6JNZ"),
    },
]

DOWNLOAD_DIR = "downloads"
CACHE_CHANNEL = int(os.environ.get("CACHE_CHANNEL", "-1005843641506") or 0)


def time_to_seconds(time):
    stringt = str(time)
    return sum(int(x) * 60 ** i for i, x in enumerate(reversed(stringt.split(":"))))


def extract_video_id(link: str) -> str:
    if not link:
        return ""
    link = link.strip()
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([0-9A-Za-z_-]{11})", link)
    if match:
        return match.group(1)
    if re.fullmatch(r"[0-9A-Za-z_-]{11}", link):
        return link
    return link.split("v=")[-1].split("&")[0]


def _is_valid_media_file(file_path: str) -> bool:
    if not file_path or not os.path.exists(file_path):
        return False
    if os.path.getsize(file_path) < 10240:
        return False
    try:
        with open(file_path, "rb") as f:
            head = f.read(32).lstrip().lower()
        if head.startswith((b"{", b"[", b"<html", b"<!doctype", b"error")):
            return False
    except Exception:
        return False
    return True


def _safe_remove(file_path: str):
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception:
            pass


async def _get_cache_channel():
    if CACHE_CHANNEL != 0:
        return CACHE_CHANNEL
    import config
    return config.LOGGER_ID


async def _upload_to_cache(video_id: str, media_type: str, file_path: str):
    try:
        from VanshikaMusic import app
        from VanshikaMusic.core.mongo import mongodb

        cache_col = mongodb.yt_cache
        channel_id = await _get_cache_channel()

        if media_type == "audio":
            sent = await app.send_audio(
                chat_id=channel_id,
                audio=file_path,
                caption=f"🎵 Cached Audio\nID: `{video_id}`",
            )
        else:
            sent = await app.send_video(
                chat_id=channel_id,
                video=file_path,
                caption=f"🎬 Cached Video\nID: `{video_id}`",
            )

        if sent:
            await cache_col.update_one(
                {"video_id": video_id, "type": media_type},
                {"$set": {"chat_id": channel_id, "message_id": sent.id}},
                upsert=True,
            )
    except Exception as e:
        print(f"[Cache Upload Error] {e}")


async def _download_from_cache(video_id: str, media_type: str, file_path: str):
    try:
        from VanshikaMusic import app
        from VanshikaMusic.core.mongo import mongodb

        cache_col = mongodb.yt_cache
        data = await cache_col.find_one({"video_id": video_id, "type": media_type})
        if not data:
            return None

        msg = await app.get_messages(data["chat_id"], data["message_id"])
        if not msg or msg.empty:
            await cache_col.delete_one({"video_id": video_id, "type": media_type})
            return None

        downloaded = await app.download_media(msg, file_name=file_path)
        if _is_valid_media_file(downloaded):
            return downloaded
        _safe_remove(downloaded)
        return None
    except Exception:
        return None


async def _save_response_to_file(resp: aiohttp.ClientResponse, file_path: str) -> bool:
    with open(file_path, "wb") as f:
        async for chunk in resp.content.iter_chunked(131072):
            f.write(chunk)
    if _is_valid_media_file(file_path):
        return True
    _safe_remove(file_path)
    return False


def _extract_download_url_from_json(data: dict, api_url: str, video_id: str, media_type: str):
    if not isinstance(data, dict):
        return None

    for key in ("link", "download_url", "url", "stream_url", "audio", "video", "file"):
        val = data.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val

    for parent in ("data", "result", "response"):
        nested = data.get(parent)
        if isinstance(nested, dict):
            for key in ("link", "download_url", "url", "stream_url", "audio", "video"):
                val = nested.get(key)
                if isinstance(val, str) and val.startswith("http"):
                    return val

    token = data.get("download_token") or data.get("token")
    if token:
        return f"{api_url}/stream/{video_id}?type={media_type}&token={token}"

    return None


async def _download_via_single_api(
    session: aiohttp.ClientSession,
    api: dict,
    video_id: str,
    media_type: str,
    file_path: str,
    timeout_sec: int,
) -> bool:
    api_name = api["name"]
    api_url = api["url"]
    api_key = api["key"]
    full_yt_url = f"https://www.youtube.com/watch?v={video_id}"

    attempts = [
        (f"{api_url}/download", {"url": video_id, "type": media_type, "api_key": api_key}),
        (f"{api_url}/download", {"url": full_yt_url, "type": media_type, "api_key": api_key}),
        (f"{api_url}/api/download", {"url": full_yt_url, "type": media_type, "key": api_key}),
    ]

    headers = {"x-api-key": api_key, "User-Agent": "Mozilla/5.0"}

    for endpoint, params in attempts:
        try:
            async with session.get(
                endpoint,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout_sec),
            ) as resp:
                if resp.status != 200:
                    print(f"[{api_name}] Status {resp.status} on {endpoint}")
                    continue

                content_type = (resp.headers.get("Content-Type") or "").lower()

                if "application/json" in content_type or "text/json" in content_type:
                    data = await resp.json(content_type=None)
                    dl_url = _extract_download_url_from_json(data, api_url, video_id, media_type)
                    if not dl_url:
                        print(f"[{api_name}] JSON mein link nahi mila: {str(data)[:150]}")
                        continue
                    async with session.get(
                        dl_url,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=timeout_sec),
                    ) as media_resp:
                        if media_resp.status == 200 and await _save_response_to_file(media_resp, file_path):
                            print(f"[{api_name}] Downloaded via JSON link: {video_id}")
                            return True
                    continue

                if "text/html" in content_type or "text/plain" in content_type:
                    print(f"[{api_name}] Invalid content-type: {content_type}")
                    continue

                if await _save_response_to_file(resp, file_path):
                    print(f"[{api_name}] Downloaded direct stream: {video_id}")
                    return True

        except Exception as e:
            print(f"[{api_name}] Error on {endpoint}: {e}")
            _safe_remove(file_path)

    return False


def _ytdlp_fallback_sync(video_id: str, media_type: str):
    url = f"https://www.youtube.com/watch?v={video_id}"
    cookie_path = os.environ.get("COOKIES_FILE", "cookies/cookies.txt")
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best" if media_type == "audio" else "best[height<=720][ext=mp4]/best[ext=mp4]/best",
        "outtmpl": os.path.join(DOWNLOAD_DIR, f"{video_id}.%(ext)s"),
        "geo_bypass": True,
        "nocheckcertificate": True,
        "quiet": True,
        "no_warnings": True,
    }
    if cookie_path and os.path.isfile(cookie_path) and os.path.getsize(cookie_path) > 0:
        ydl_opts["cookiefile"] = cookie_path
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            if _is_valid_media_file(filename):
                return filename
    except Exception as e:
        print(f"[yt-dlp Fallback Error] {e}")
    return None


async def _ytdlp_search_many(query: str, limit: int = 1):
    def _run():
        target = query if query.startswith("http") else f"ytsearch{limit}:{query}"
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": True,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(target, download=False)
                entries = (info or {}).get("entries") or ([info] if info and info.get("id") else [])
                out = []
                for e in entries[:limit]:
                    if not e:
                        continue
                    vid = e.get("id") or ""
                    dur = int(e.get("duration") or 0)
                    mm, ss = divmod(dur, 60)
                    thumbs = e.get("thumbnails") or []
                    thumb = ((thumbs[-1].get("url") if thumbs else "") or "").split("?")[0]
                    out.append({
                        "title": e.get("title") or query,
                        "link": e.get("webpage_url") or e.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else ""),
                        "vidid": vid,
                        "duration_min": f"{mm}:{ss:02d}" if dur else "0:00",
                        "duration_sec": dur,
                        "thumb": thumb,
                    })
                return out
        except Exception as err:
            print(f"[yt-dlp Search Fallback Error] {err}")
            return []

    return await asyncio.to_thread(_run)


async def _download_media(link: str, media_type: str) -> str:
    video_id = extract_video_id(link)
    if not video_id or len(video_id) < 3:
        return None

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    ext = "mp3" if media_type == "audio" else "mp4"
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.{ext}")

    if os.path.exists(file_path):
        if _is_valid_media_file(file_path):
            return file_path
        _safe_remove(file_path)

    cached_file = await _download_from_cache(video_id, media_type, file_path)
    if cached_file:
        return cached_file

    timeout_sec = 300 if media_type == "audio" else 600
    async with aiohttp.ClientSession() as session:
        for api in APIS:
            if not api["url"]:
                continue
            success = await _download_via_single_api(
                session, api, video_id, media_type, file_path, timeout_sec
            )
            if success:
                asyncio.create_task(_upload_to_cache(video_id, media_type, file_path))
                return file_path

    print(f"[Fallback] Dono APIs fail hui, trying yt-dlp for {video_id}...")
    fallback_file = await asyncio.to_thread(_ytdlp_fallback_sync, video_id, media_type)
    if fallback_file:
        asyncio.create_task(_upload_to_cache(video_id, media_type, fallback_file))
        return fallback_file

    return None


async def download_song(link: str) -> str:
    return await _download_media(link, "audio")


async def download_video(link: str) -> str:
    return await _download_media(link, "video")


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:youtube\.com|youtu\.be)"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

    async def exists(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        return bool(re.search(self.regex, link))

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        for message in messages:
            if message.entities:
                for entity in message.entities:
                    if entity.type == MessageEntityType.URL:
                        text = message.text or message.caption
                        return text[entity.offset: entity.offset + entity.length]
            elif message.caption_entities:
                for entity in message.caption_entities:
                    if entity.type == MessageEntityType.TEXT_LINK:
                        return entity.url
        return None

    async def _search_results(self, link: str, limit: int = 1):
        try:
            results = VideosSearch(link, limit=limit)
            data = (await results.next()).get("result") or []
            if data:
                return data
        except Exception as e:
            print(f"[VideosSearch error] {e}")

        fb = await _ytdlp_search_many(link, limit=limit)
        return [
            {
                "title": x["title"],
                "duration": x["duration_min"],
                "thumbnails": [{"url": x["thumb"]}] if x["thumb"] else [],
                "id": x["vidid"],
                "link": x["link"],
            }
            for x in fb
        ]

    async def details(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        rows = await self._search_results(link, limit=1)
        if not rows:
            return None, None, 0, None, None
        r = rows[0]
        title = r.get("title") or link
        duration_min = r.get("duration") or "0:00"
        thumbs = r.get("thumbnails") or []
        thumbnail = (thumbs[0].get("url") if thumbs else "").split("?")[0]
        vidid = r.get("id") or ""
        duration_sec = int(time_to_seconds(duration_min)) if duration_min else 0
        return title, duration_min, duration_sec, thumbnail, vidid

    async def title(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        rows = await self._search_results(link, limit=1)
        return rows[0].get("title") if rows else None

    async def duration(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        rows = await self._search_results(link, limit=1)
        return rows[0].get("duration") if rows else None

    async def thumbnail(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        rows = await self._search_results(link, limit=1)
        thumbs = (rows[0].get("thumbnails") or []) if rows else []
        return thumbs[0].get("url").split("?")[0] if thumbs else None

    async def video(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            downloaded_file = await download_video(link)
            if downloaded_file:
                return 1, downloaded_file
            return 0, "Video download failed"
        except Exception as e:
            return 0, f"Video download error: {e}"

    async def playlist(self, link, limit, user_id, videoid: Union[bool, str] = None):
        if videoid:
            link = self.listbase + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            plist = await Playlist.get(link)
        except Exception:
            return []
        videos = plist.get("videos") or []
        ids = []
        for data in videos[:limit]:
            if not data:
                continue
            vid = data.get("id")
            if not vid:
                continue
            ids.append(vid)
        return ids

    async def track(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        rows = await self._search_results(link, limit=1)
        if not rows:
            return None, None
        r = rows[0]
        title = r.get("title") or link
        duration_min = r.get("duration") or "0:00"
        vidid = r.get("id") or ""
        yturl = r.get("link") or (self.base + vidid if vidid else "")
        thumbs = r.get("thumbnails") or []
        thumbnail = (thumbs[0].get("url") if thumbs else "").split("?")[0]
        track_details = {
            "title": title,
            "link": yturl,
            "vidid": vidid,
            "duration_min": duration_min,
            "thumb": thumbnail,
        }
        return track_details, vidid

    async def formats(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        ytdl_opts = {"quiet": True}
        ydl = yt_dlp.YoutubeDL(ytdl_opts)
        with ydl:
            formats_available = []
            r = ydl.extract_info(link, download=False)
            for format in r["formats"]:
                try:
                    if "dash" not in str(format["format"]).lower():
                        formats_available.append(
                            {
                                "format": format["format"],
                                "filesize": format.get("filesize"),
                                "format_id": format["format_id"],
                                "ext": format["ext"],
                                "format_note": format["format_note"],
                                "yturl": link,
                            }
                        )
                except Exception:
                    continue
        return formats_available, link

    async def slider(self, link: str, query_type: int, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        rows = await self._search_results(link, limit=10)
        if not rows:
            return None, None, None, None
        idx = min(max(query_type, 0), len(rows) - 1)
        r = rows[idx]
        title = r.get("title") or link
        duration_min = r.get("duration") or "0:00"
        vidid = r.get("id") or ""
        thumbs = r.get("thumbnails") or []
        thumbnail = (thumbs[0].get("url") if thumbs else "").split("?")[0]
        return title, duration_min, thumbnail, vidid

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
    ) -> str:
        if videoid:
            link = self.base + link
        try:
            if video:
                downloaded_file = await download_video(link)
            else:
                downloaded_file = await download_song(link)
            if downloaded_file:
                return downloaded_file, True
            return None, False
        except Exception as e:
            print(f"[YouTube.download Error] {e}")
            return None, False


YouTube = YouTubeAPI()
