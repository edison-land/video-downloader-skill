"""Platform detection and normalized parsing (all via TikHub)."""

from __future__ import annotations

import re
import urllib.parse

import httpx

from .tikhub import TikHub, TikHubError

REFERERS = {
    "douyin": "https://www.douyin.com/",
    "tiktok": "https://www.tiktok.com/",
    "bilibili": "https://www.bilibili.com/",
    "xiaohongshu": "https://www.xiaohongshu.com/",
    "wechat_channels": "https://channels.weixin.qq.com/",
}


def detect_platform(url: str) -> str | None:
    u = url.lower()
    if "douyin.com" in u or "iesdouyin" in u:
        return "douyin"
    if "tiktok.com" in u:
        return "tiktok"
    if "bilibili.com" in u or "b23.tv" in u:
        return "bilibili"
    if "xiaohongshu.com" in u or "xhslink.com" in u:
        return "xiaohongshu"
    if "channels.weixin.qq.com" in u or "weixin.qq.com/sph" in u or "finder" in u:
        return "wechat_channels"
    return None


def _first(d, *keys):
    for k in keys:
        v = d.get(k) if isinstance(d, dict) else None
        if v:
            return v
    return None


def _url_from_list(obj):
    """Extract a URL string from a {url_list: [...]} object."""
    if isinstance(obj, dict):
        lst = obj.get("url_list") or []
        return lst[0] if lst else None
    return obj


def _resolve_redirect(url: str) -> str:
    with httpx.Client(follow_redirects=True, timeout=30) as c:
        return str(c.get(url).url)


# ----------------------------- ByteDance (Douyin / TikTok) -----------------------------

def _parse_aweme(detail: dict, platform: str) -> dict:
    video = detail.get("video") or {}
    aweme_type = detail.get("aweme_type")
    images = detail.get("images") or detail.get("image_post_info", {}).get("images")

    author = detail.get("author") or {}
    stats = detail.get("statistics") or {}
    cover = _url_from_list(video.get("cover") or video.get("origin_cover"))

    result = {
        "platform": platform,
        "id": str(detail.get("aweme_id") or ""),
        "title": detail.get("desc") or "",
        "author": author.get("nickname") or author.get("unique_id"),
        "cover": cover,
        "stats": {
            "like": stats.get("digg_count"),
            "comment": stats.get("comment_count"),
            "collect": stats.get("collect_count"),
            "share": stats.get("share_count"),
        },
        "referer": REFERERS[platform],
    }

    # Image post
    if images:
        img_urls = []
        for it in images:
            u = _url_from_list(it.get("url_list") and {"url_list": it["url_list"]} or it.get("display_image") or it)
            if not u and isinstance(it, dict):
                u = _url_from_list(it.get("url_list"))
            if u:
                img_urls.append(u)
        if img_urls:
            result.update({"type": "image", "images": img_urls})
            return result

    # Video: prefer h264 for compatibility, then generic play_addr
    play = (
        _url_from_list(video.get("play_addr_h264"))
        or _url_from_list(video.get("play_addr"))
        or _url_from_list(video.get("download_addr"))
    )
    result.update({"type": "video", "video_url": play})
    return result


def parse_douyin(th: TikHub, url: str) -> dict:
    data = th.get("/api/v1/douyin/web/fetch_one_video_by_share_url", {"share_url": url})
    detail = data.get("data", {}).get("aweme_detail")
    if not detail:
        raise TikHubError("Douyin: no aweme_detail (deleted video or bad link).")
    return _parse_aweme(detail, "douyin")


def parse_tiktok(th: TikHub, url: str) -> dict:
    data = th.get("/api/v1/tiktok/app/v3/fetch_one_video_by_share_url", {"share_url": url})
    d = data.get("data", {})
    detail = d.get("aweme_detail") or d.get("aweme_details") or d
    if isinstance(detail, list):
        detail = detail[0]
    if not detail or not detail.get("video"):
        raise TikHubError("TikTok: no video detail (deleted video or bad link).")
    return _parse_aweme(detail, "tiktok")


# ----------------------------- Bilibili -----------------------------

def parse_bilibili(th: TikHub, url: str) -> dict:
    if "b23.tv" in url:
        url = _resolve_redirect(url)
    m = re.search(r"(BV[A-Za-z0-9]+)", url)
    if not m:
        raise TikHubError("Bilibili: cannot find BV id in URL.")
    bv = m.group(1)

    info = th.get("/api/v1/bilibili/web/fetch_one_video", {"bv_id": bv}).get("data", {})
    view = info.get("data") or info.get("View") or info
    cid = view.get("cid") or (view.get("pages") or [{}])[0].get("cid")
    if not cid:
        raise TikHubError("Bilibili: cannot resolve cid.")

    play = th.get("/api/v1/bilibili/web/fetch_video_playurl", {"bv_id": bv, "cid": str(cid)}).get("data", {})
    dash = play.get("dash") or (play.get("data") or {}).get("dash") or {}
    vlist = dash.get("video") or []
    alist = dash.get("audio") or []
    if not vlist or not alist:
        raise TikHubError("Bilibili: no dash video/audio streams.")

    def pick(item):
        cands = [item.get("baseUrl") or item.get("base_url")]
        cands += item.get("backupUrl") or item.get("backup_url") or []
        cands = [c for c in cands if c]
        for c in cands:
            if "upos" in c or "bilivideo.com" in c or "akamaized" in c:
                return c
        return cands[0] if cands else None

    owner = view.get("owner") or {}
    stat = view.get("stat") or {}
    return {
        "platform": "bilibili",
        "type": "video",
        "id": bv,
        "title": view.get("title"),
        "author": owner.get("name"),
        "cover": view.get("pic"),
        "stats": {"like": stat.get("like"), "comment": stat.get("reply"),
                  "collect": stat.get("favorite"), "share": stat.get("share")},
        "video_url": pick(vlist[0]),
        "audio_url": pick(alist[0]),
        "referer": REFERERS["bilibili"],
    }


# ----------------------------- Xiaohongshu -----------------------------

def _xhs_id_token(url: str) -> tuple[str, str]:
    link = re.search(r"https?://[^\s，,]+", url)
    real = link.group(0) if link else url
    if "xhslink.com" in real:
        real = _resolve_redirect(real)
    parsed = urllib.parse.urlparse(real)
    m = re.search(r"/(?:explore|discovery/item)/([0-9a-fA-F]+)", parsed.path) or \
        re.search(r"/([0-9a-fA-F]{20,})", parsed.path)
    if not m:
        raise TikHubError("Xiaohongshu: cannot find note id in URL.")
    token = urllib.parse.parse_qs(parsed.query).get("xsec_token", [""])[0]
    return m.group(1), token


def _xhs_pick_image(img: dict) -> str | None:
    u = img.get("url_default") or img.get("url") or img.get("url_pre")
    if not u:
        for info in img.get("info_list", []):
            if info.get("image_scene") == "WB_DFT" and info.get("url"):
                return info["url"]
        info_list = img.get("info_list", [])
        if info_list:
            u = info_list[-1].get("url")
    return u


def parse_xiaohongshu(th: TikHub, url: str) -> dict:
    note_id, token = _xhs_id_token(url)
    data = th.get("/api/v1/xiaohongshu/web_v3/fetch_note_detail",
                  {"note_id": note_id, "xsec_token": token})
    items = (data.get("data", {}).get("data", {}) or {}).get("items", [])
    note = items[0].get("note_card", {}) if items else {}
    if not note:
        raise TikHubError("Xiaohongshu: note not found (needs a valid xsec_token from the share link).")

    image_list = note.get("image_list", [])
    cover = _xhs_pick_image(image_list[0]) if image_list else None
    interact = note.get("interact_info", {})
    user = note.get("user", {})
    base = {
        "platform": "xiaohongshu",
        "id": note_id,
        "title": note.get("title") or note.get("desc"),
        "author": user.get("nickname"),
        "cover": cover,
        "stats": {"like": interact.get("liked_count"), "comment": interact.get("comment_count"),
                  "collect": interact.get("collected_count"), "share": interact.get("share_count")},
        "referer": REFERERS["xiaohongshu"],
    }
    if note.get("type") == "video":
        stream = note.get("video", {}).get("media", {}).get("stream", {})
        video_url = None
        for codec in ("h264", "h265", "h266", "av1"):
            arr = stream.get(codec) or []
            if arr:
                video_url = arr[0].get("master_url") or (arr[0].get("backup_urls") or [None])[0]
                if video_url:
                    break
        base.update({"type": "video", "video_url": video_url})
    else:
        base.update({"type": "image", "images": [u for u in (_xhs_pick_image(i) for i in image_list) if u]})
    return base


# ----------------------------- WeChat Channels -----------------------------

def _wc_body(url: str) -> dict:
    link = re.search(r"https?://[^\s，,]+", url)
    raw = link.group(0) if link else url.strip()
    if raw.isdigit():
        return {"object_id": raw}
    m = re.search(r"weixin\.qq\.com/sph/([A-Za-z0-9]+)", raw)
    if m:
        return {"share_url": f"https://weixin.qq.com/sph/{m.group(1)}/"}
    token = urllib.parse.parse_qs(urllib.parse.urlparse(raw).query).get("id", [None])[0]
    if token and re.fullmatch(r"[A-Za-z0-9]+", token):
        return {"share_url": f"https://weixin.qq.com/sph/{token}/"}
    raise TikHubError("WeChat Channels: cannot resolve video id from URL.")


def parse_wechat_channels(th: TikHub, url: str) -> dict:
    body = _wc_body(url)
    body["raw"] = True
    data = th.post("/api/v1/wechat_channels/v2/fetch_video_detail", body).get("data", {})
    obj = data.get("objectDesc", {}) or {}
    media = (obj.get("media") or [{}])[0]

    video_url = (media.get("url") or "") + (media.get("urlToken") or "")
    if video_url and "X-snsvideoflag" not in video_url:
        video_url += ("&" if "?" in video_url else "?") + "X-snsvideoflag=xWT111"  # highest quality
    cover = ""
    if media.get("thumbUrl"):
        cover = media["thumbUrl"] + (media.get("thumbUrlToken") or "")

    contact = data.get("contact", {}) or {}
    return {
        "platform": "wechat_channels",
        "type": "video",
        "id": str(data.get("id") or ""),
        "title": obj.get("shortTitle") or obj.get("description"),
        "author": data.get("nickname") or contact.get("nickname"),
        "cover": cover,
        "stats": {"like": data.get("likeCount"), "comment": data.get("commentCount"),
                  "collect": data.get("favCount"), "share": data.get("forwardCount")},
        "video_url": video_url,
        "decode_key": media.get("decodeKey"),
        "referer": REFERERS["wechat_channels"],
    }


PARSERS = {
    "douyin": parse_douyin,
    "tiktok": parse_tiktok,
    "bilibili": parse_bilibili,
    "xiaohongshu": parse_xiaohongshu,
    "wechat_channels": parse_wechat_channels,
}


def parse(th: TikHub, url: str) -> dict:
    platform = detect_platform(url)
    if not platform:
        raise TikHubError(f"Unsupported or unrecognized URL: {url}")
    return PARSERS[platform](th, url)
