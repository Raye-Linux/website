import asyncio
import base64
import shutil
from types import SimpleNamespace

import pytest

from raye_site import discord_media as media

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def item(url="https://cdn.discordapp.com/a/b/c.png", name="c.png", mime="image/png", size=100):
    return SimpleNamespace(url=url, filename=name, content_type=mime, size=size)


@pytest.mark.parametrize("url, ok", [
    ("https://cdn.discordapp.com/attachments/1/2/a.png", True),
    ("https://media.discordapp.net/attachments/1/2/a.png?x=1", True),
    ("http://cdn.discordapp.com/a.png", False),
    ("https://cdn.discordapp.com.evil.example/a.png", False),
    ("https://evil.example/cdn.discordapp.com/a.png", False),
    ("https://cdn.discordapp.com@evil.example/a.png", False),
    ("https://user@cdn.discordapp.com/a.png", False),
    ("https://cdn.discordapp.com:8443/a.png", False),
    ("https://192.168.8.232:11434/a.png", False),
])
def test_only_discord_attachment_hosts_are_accepted(url, ok):
    assert media.is_discord_url(url) is ok


def test_size_cap_and_type_filter_skip_attachments_without_downloading():
    calls = []

    async def fetch(url, limit):
        calls.append(url)
        return PNG

    big = item(size=media.MAX_IMAGE_BYTES + 1)
    pdf = item(name="doc.pdf", mime="application/pdf")
    assert asyncio.run(media.collect([big, pdf], fetch)) == []
    assert calls == []


def test_png_is_passed_through_and_total_is_capped_at_four():
    async def fetch(url, limit):
        return PNG

    images = asyncio.run(media.collect([item() for _ in range(6)], fetch))
    assert images == [base64.b64encode(PNG).decode()] * media.MAX_IMAGES


def test_failed_download_is_skipped_not_raised():
    async def fetch(url, limit):
        raise OSError("down")

    assert asyncio.run(media.collect([item()], fetch)) == []


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg missing")
def test_video_gives_three_frames_and_leaves_no_file(tmp_path, monkeypatch):
    import subprocess
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=160x120:r=10",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setenv("TMPDIR", str(scratch))
    monkeypatch.setattr(media.tempfile, "tempdir", None)

    async def fetch(url, limit):
        return video.read_bytes()

    images = asyncio.run(media.collect([item(name="v.mp4", mime="video/mp4")], fetch))
    assert len(images) == 3
    assert all(base64.b64decode(i).startswith(b"\xff\xd8") for i in images)
    assert list(scratch.iterdir()) == []


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg missing")
def test_gif_first_frame_becomes_jpeg(tmp_path):
    import subprocess
    gif = tmp_path / "a.gif"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=64x64:r=5",
                    str(gif)], check=True)

    async def fetch(url, limit):
        return gif.read_bytes()

    images = asyncio.run(media.collect([item(name="a.gif", mime="image/gif")], fetch))
    assert len(images) == 1 and base64.b64decode(images[0]).startswith(b"\xff\xd8")
