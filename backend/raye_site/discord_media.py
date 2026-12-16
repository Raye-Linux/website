"""Images and video frames from Discord attachments, kept in memory only."""
import asyncio
import base64
import logging
import os
import tempfile
from urllib.parse import urlsplit

LOG = logging.getLogger(__name__)
HOSTS = frozenset({"cdn.discordapp.com", "media.discordapp.net"})
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_IMAGES = 4
FRAME_POSITIONS = (0.0, 0.5, 0.95)
FFMPEG_TIMEOUT = 20
TOTAL_TIMEOUT = 45
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
VIDEO_EXTENSIONS = (".mp4", ".webm", ".mov")
SCALE = "scale='min(1280,iw)':-2"


def is_discord_url(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme == "https" and parts.hostname in HOSTS
                and parts.username is None and parts.port in (None, 443))
    except ValueError:
        return False


def kind(attachment):
    name = (attachment.filename or "").lower().split("?")[0]
    mime = (getattr(attachment, "content_type", None) or "").lower()
    if name.endswith(IMAGE_EXTENSIONS) and (not mime or mime.startswith("image/")):
        return "image"
    if name.endswith(VIDEO_EXTENSIONS) and (not mime or mime.startswith("video/")):
        return "video"
    return None


def limit_for(media_kind):
    return MAX_VIDEO_BYTES if media_kind == "video" else MAX_IMAGE_BYTES


def usable(attachment):
    media_kind = kind(attachment)
    return (media_kind is not None and is_discord_url(attachment.url)
            and 0 < (attachment.size or 0) <= limit_for(media_kind))


def is_jpeg_or_png(data):
    return data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")


async def run(args, data=None):
    process = await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.PIPE if data is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(process.communicate(data), FFMPEG_TIMEOUT)
    except BaseException:
        process.kill()
        await process.wait()
        raise
    if process.returncode != 0:
        raise ValueError("ffmpeg failed")
    return out


async def first_frame(data, runner=run):
    return await runner(["ffmpeg", "-v", "error", "-i", "pipe:0", "-frames:v", "1", "-vf", SCALE,
                         "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"], data)


async def video_frames(data, runner=run):
    descriptor, path = tempfile.mkstemp(prefix="raye-ai-")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        probe = await runner(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", path])
        duration = max(float(probe.decode().strip() or 0), 0.0)
        frames = []
        for position in FRAME_POSITIONS:
            at = duration * position
            frames.append(await runner(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", path,
                                        "-frames:v", "1", "-vf", SCALE, "-f", "image2pipe",
                                        "-vcodec", "mjpeg", "pipe:1"]))
        return [frame for frame in frames if frame]
    finally:
        os.unlink(path)


async def images_from(attachment, fetch, runner=run):
    media_kind = kind(attachment)
    data = await fetch(attachment.url, limit_for(media_kind))
    if media_kind == "video":
        return await video_frames(data, runner)
    if is_jpeg_or_png(data):
        return [data]
    return [await first_frame(data, runner)]


async def collect(attachments, fetch, runner=run):
    """Base64 images for the usable attachments; never raises, never touches a non-Discord URL."""
    images = []

    async def work():
        for attachment in attachments:
            if len(images) >= MAX_IMAGES:
                return
            if not usable(attachment):
                continue
            try:
                found = await images_from(attachment, fetch, runner)
            except (ValueError, OSError, TimeoutError, asyncio.TimeoutError) as exc:
                LOG.warning("Attachment not read (%s)", type(exc).__name__)
                continue
            for data in found:
                if data and len(images) < MAX_IMAGES:
                    images.append(base64.b64encode(data).decode("ascii"))

    try:
        await asyncio.wait_for(work(), TOTAL_TIMEOUT)
    except (TimeoutError, asyncio.TimeoutError):
        LOG.warning("Attachments timed out")
    return images
