---
name: video-downloader-skill
description: Download videos and image posts (no watermark) from Douyin (抖音), TikTok, Bilibili (B站), Xiaohongshu (小红书/RED), and WeChat Channels (微信视频号) via the TikHub API. Use when the user pastes a share link / URL from any of these platforms and wants to download the video or images, or extract the direct media URL / metadata. Handles WeChat Channels decryption and Bilibili audio/video merge automatically. Requires a TikHub API key (prompt the user for it, or read it from TIKHUB_API_KEY / a .env file).
---

# 多平台视频下载 (Douyin / TikTok / Bilibili / 小红书 / 视频号)

用本目录的 `vdl` 工具下载，不要重写下载逻辑。所有平台走 TikHub，无需签名/Cookie。

## 前置检查

1. 依赖：`pip install -r requirements.txt`（仅 httpx）。B站下载还需系统装 `ffmpeg`。
2. **TikHub API Key**（所有平台都需要）：按顺序获取
   - 检查环境变量 `TIKHUB_API_KEY`，或本目录/当前目录的 `.env` 里是否有 `TIKHUB_API_KEY=`：
     ```bash
     [ -n "$TIKHUB_API_KEY" ] || grep -q '^TIKHUB_API_KEY=' .env 2>/dev/null && echo "已配置" || echo "未配置"
     ```
   - **未配置时向用户索取**：提示“需要 TikHub API Key，请粘贴（可在 https://tikhub.io 免费注册、每日签到领额度）”。拿到后写入 gitignore 的 `.env`：
     ```bash
     echo 'TIKHUB_API_KEY=<用户提供的KEY>' >> .env
     ```
   - 不要把 Key 写进任何会进 git 的文件；`.env` 已在 `.gitignore`。

## 用法

```bash
# 下载单个/多个（自动识别平台、自动解密/合并）
python -m vdl -o <输出目录> "<链接1>" "<链接2>"

# 只看元数据，不下载
python -m vdl --info "<链接>"

# 显式传 key（覆盖 env/.env）
python -m vdl --key <KEY> "<链接>"
```

## 链接形式

- 抖音：`douyin.com/video/<id>` 或 `v.douyin.com/<短链>`
- TikTok：`tiktok.com/@user/video/<id>`
- B站：`bilibili.com/video/BV...` 或 `b23.tv/<短链>`
- 小红书：`xiaohongshu.com/explore/<id>?xsec_token=...`（**必须带 xsec_token**）或 `xhslink.com/<短链>`
- 视频号：`channels.weixin.qq.com/finder-preview/pages/sph?id=...` 或 `weixin.qq.com/sph/<token>`

## 注意

- 微信视频号视频加密，工具会自动用 `decode_key` 纯 Python 解密（`vdl/isaac64.py`），产物为可播放 MP4，默认最高清晰度。
- B站音视频分离，自动 ffmpeg 合并；若报缺 ffmpeg，提示用户安装。
- 小红书链接不带 `xsec_token` 会解析失败，需让用户从“分享→复制链接”重新获取。
- 费用：约 $0.001/次解析，失败不计费。
