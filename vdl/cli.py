"""Command-line interface for the multi-platform video downloader."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .platforms import parse, detect_platform
from .downloader import download
from .tikhub import TikHub, TikHubError


def _load_env_key() -> str | None:
    # 1) environment variable
    key = os.environ.get("TIKHUB_API_KEY")
    if key:
        return key.strip()
    # 2) .env in current dir or its parents
    for base in [Path.cwd(), *Path.cwd().parents]:
        env = base / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line.startswith("TIKHUB_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
            break
    return None


def _resolve_key(cli_key: str | None) -> str:
    key = cli_key or _load_env_key()
    if not key:
        sys.stderr.write(
            "\n[!] No TikHub API key found.\n"
            "    Get a free key at https://tikhub.io (daily check-in gives free credits),\n"
            "    then either:\n"
            "      - export TIKHUB_API_KEY=your_key\n"
            "      - add a line `TIKHUB_API_KEY=your_key` to a .env file, or\n"
            "      - pass --key your_key\n\n"
        )
        raise SystemExit(2)
    return key


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vdl",
        description="Download videos/images from Douyin, TikTok, Bilibili, Xiaohongshu, and WeChat Channels via TikHub.",
    )
    p.add_argument("urls", nargs="*", help="One or more share links / URLs.")
    p.add_argument("-o", "--output", default="downloads", help="Output directory (default: ./downloads).")
    p.add_argument("-i", "--info", action="store_true", help="Only print parsed metadata (JSON); do not download.")
    p.add_argument("--key", help="TikHub API key (overrides env / .env).")
    p.add_argument("--input-file", help="Read URLs from a file (one per line).")
    return p


def _collect_urls(args) -> list[str]:
    urls = list(args.urls)
    if args.input_file:
        for line in Path(args.input_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    return urls


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    urls = _collect_urls(args)
    if not urls:
        build_parser().print_help()
        return 1

    key = _resolve_key(args.key)
    th = TikHub(key)
    out_dir = Path(args.output).expanduser()

    exit_code = 0
    for idx, url in enumerate(urls, 1):
        platform = detect_platform(url) or "?"
        prefix = f"[{idx}/{len(urls)}] ({platform})"
        try:
            item = parse(th, url)
            if args.info:
                print(json.dumps(item, ensure_ascii=False, indent=2))
                continue
            print(f"{prefix} {item.get('title') or item.get('id')!s:.50} — downloading...")
            path = download(item, out_dir)
            print(f"{prefix} saved: {path}")
        except (TikHubError, RuntimeError) as exc:
            sys.stderr.write(f"{prefix} FAILED: {exc}\n")
            exit_code = 1
        except Exception as exc:  # noqa: BLE001
            sys.stderr.write(f"{prefix} ERROR: {exc}\n")
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
