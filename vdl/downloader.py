"""Download normalized media items (video / image / bilibili merge / wechat decrypt)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import httpx

from .isaac64 import decrypt_video

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


def _headers(referer: str | None) -> dict:
    h = {"User-Agent": UA}
    if referer:
        h["Referer"] = referer
    return h


def _safe(name: str, maxlen: int = 80) -> str:
    name = re.sub(r"[\\/:*?\"<>|\n\r\t]", "_", (name or "").strip())
    return (name[:maxlen] or "video").strip("._ ")


_RETRIES = 3


def _stream_to(url: str, path: Path, referer: str | None) -> None:
    last_exc = None
    for attempt in range(_RETRIES):
        try:
            with httpx.Client(follow_redirects=True, timeout=300) as c:
                with c.stream("GET", url, headers=_headers(referer)) as r:
                    r.raise_for_status()
                    with open(path, "wb") as f:
                        for chunk in r.iter_bytes():
                            f.write(chunk)
            return
        except (httpx.HTTPError, httpx.StreamError) as exc:
            last_exc = exc  # CDN nodes sometimes drop mid-stream; retry
    raise RuntimeError(f"Download failed after {_RETRIES} attempts: {last_exc}")


def _get_bytes(url: str, referer: str | None) -> bytes:
    last_exc = None
    for attempt in range(_RETRIES):
        try:
            with httpx.Client(follow_redirects=True, timeout=300) as c:
                r = c.get(url, headers=_headers(referer))
                r.raise_for_status()
                return r.content
        except httpx.HTTPError as exc:
            last_exc = exc
    raise RuntimeError(f"Download failed after {_RETRIES} attempts: {last_exc}")


def _base_name(item: dict) -> str:
    author = _safe(item.get("author") or "", 30)
    title = _safe(item.get("title") or item.get("id") or "video", 50)
    return f"{author}-{title}" if author else title


def download(item: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    referer = item.get("referer")
    base = _base_name(item)

    if item.get("type") == "image":
        urls = item.get("images") or []
        if not urls:
            raise RuntimeError("No image URLs found.")
        if len(urls) == 1:
            data = _get_bytes(urls[0], referer)
            ext = "jpg"
            path = _unique(out_dir / f"{base}.{ext}")
            path.write_bytes(data)
            return path
        # multiple images -> zip
        tmp = Path(tempfile.mkdtemp())
        files = []
        for i, u in enumerate(urls, 1):
            data = _get_bytes(u, referer)
            fp = tmp / f"{i}.jpg"
            fp.write_bytes(data)
            files.append(fp)
        path = _unique(out_dir / f"{base}.zip")
        with zipfile.ZipFile(path, "w") as z:
            for fp in files:
                z.write(fp, fp.name)
        shutil.rmtree(tmp, ignore_errors=True)
        return path

    # video
    video_url = item.get("video_url")
    if not video_url:
        raise RuntimeError("No video URL found.")
    path = _unique(out_dir / f"{base}.mp4")

    # Bilibili: separate audio+video -> ffmpeg merge
    if item.get("audio_url"):
        _require_ffmpeg()
        tmp = Path(tempfile.mkdtemp())
        vpath, apath = tmp / "v.m4s", tmp / "a.m4s"
        _stream_to(video_url, vpath, referer)
        _stream_to(item["audio_url"], apath, referer)
        cmd = ["ffmpeg", "-y", "-i", str(vpath), "-i", str(apath),
               "-c:v", "copy", "-c:a", "copy", "-f", "mp4", str(path)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        shutil.rmtree(tmp, ignore_errors=True)
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg merge failed: {res.stderr[-300:]}")
        return path

    # WeChat Channels: encrypted -> download then decrypt first 128KB
    if item.get("decode_key") is not None:
        data = _get_bytes(video_url, referer)
        data = decrypt_video(data, item["decode_key"])
        path.write_bytes(data)
        return path

    # Plain video
    _stream_to(video_url, path, referer)
    return path


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix, i = path.stem, path.suffix, 1
    while True:
        cand = path.with_name(f"{stem}_{i}{suffix}")
        if not cand.exists():
            return cand
        i += 1


def _require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg is required to download Bilibili videos (audio/video merge). "
            "Install it: macOS `brew install ffmpeg`, Ubuntu `apt install ffmpeg`."
        )
