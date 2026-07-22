# video-downloader-skill

一个**独立、零签名维护**的多平台短视频/图文下载工具，支持：

| 平台 | Platform | 视频 | 图文 | 备注 |
|---|---|:--:|:--:|---|
| 抖音 | Douyin | ✅ | ✅ | 无水印 |
| TikTok | TikTok | ✅ | ✅ | 无水印 |
| 哔哩哔哩 | Bilibili | ✅ | — | 自动 ffmpeg 合并音视频 |
| 小红书 | Xiaohongshu / RED | ✅ | ✅ | 无水印 |
| 微信视频号 | WeChat Channels | ✅ | — | **纯 Python 自动解密** |

所有平台的数据都通过 [TikHub](https://tikhub.io) API 获取，因此**不需要自己维护任何签名 / Cookie**。微信视频号的视频是加密的，本工具内置纯 Python 的 Isaac64 解密（无需浏览器 / Node / WASM），下载即得可播放 MP4。

> A standalone, no-signature-maintenance downloader for Douyin, TikTok, Bilibili, Xiaohongshu and WeChat Channels. All parsing goes through the [TikHub](https://tikhub.io) API — bring your own key, no cookies or signature reverse-engineering to maintain. WeChat Channels videos are decrypted in pure Python.

---

## 安装 / Install

需要 Python 3.10+。B站下载需要系统装有 `ffmpeg`（`brew install ffmpeg` / `apt install ffmpeg`）。

```bash
git clone https://github.com/edison-land/video-downloader-skill.git
cd video-downloader-skill
pip install -r requirements.txt   # 仅依赖 httpx / only depends on httpx
```

## TikHub API Key

本工具通过 TikHub 获取数据，需要一个 API Key（在 [tikhub.io](https://tikhub.io) 免费注册，每日签到可领免费额度）。费用极低：约 **$0.001 / 次解析**（$1 ≈ 上千次）。

三种提供方式，任选其一：

```bash
# 1) 环境变量
export TIKHUB_API_KEY=你的key

# 2) 在项目根目录放一个 .env 文件（已被 .gitignore）
echo 'TIKHUB_API_KEY=你的key' > .env

# 3) 命令行参数
python -m vdl --key 你的key "<链接>"
```

## 使用 / Usage

```bash
# 下载单个（任意平台，自动识别）
python -m vdl "https://www.douyin.com/video/xxxxxxxxx"

# 指定输出目录
python -m vdl -o ~/Downloads "https://weixin.qq.com/sph/xxxxxx"

# 批量下载
python -m vdl "链接1" "链接2" "链接3"
python -m vdl --input-file urls.txt

# 只看解析出的元数据（JSON），不下载
python -m vdl --info "https://www.xiaohongshu.com/explore/xxx?xsec_token=xxx"
```

支持的链接形式：

- 抖音：`https://www.douyin.com/video/<id>`、`https://v.douyin.com/<短链>/`
- TikTok：`https://www.tiktok.com/@user/video/<id>`、短链
- B站：`https://www.bilibili.com/video/BV...`、`https://b23.tv/<短链>`
- 小红书：`https://www.xiaohongshu.com/explore/<id>?xsec_token=...`、`https://xhslink.com/<短链>`
- 视频号：`https://channels.weixin.qq.com/finder-preview/pages/sph?id=...`、`https://weixin.qq.com/sph/<token>`

> 小红书完整链接必须带 `xsec_token`（从 App/网页“分享 → 复制链接”得到），否则无法解析。

## 作为 Claude Code / Agent Skill 使用

仓库自带 [`SKILL.md`](./SKILL.md)。把整个目录放进你的 skills 目录（如 `~/.claude/skills/video-downloader-skill/`），即可在对话里直接说“下载这个链接”，Agent 会自动检查 / 索取 TikHub Key 并调用本工具。

## 作为 Python 库使用 / As a library

```python
from vdl import TikHub, parse, download
from pathlib import Path

th = TikHub("你的key")
item = parse(th, "https://weixin.qq.com/sph/xxxxxx")   # 归一化元数据
path = download(item, Path("downloads"))               # 下载（自动解密/合并）
print(item["title"], "->", path)
```

## 工作原理 / How it works

- 抖音 / TikTok：TikHub 的 `fetch_one_video_by_share_url`，取 `video.play_addr`（无水印直链）。
- B站：`fetch_one_video` 拿 cid → `fetch_video_playurl` 拿 dash 音视频流（优先 upos 稳定 CDN）→ ffmpeg 合并。
- 小红书：从链接解析 `note_id` + `xsec_token` → `web_v3/fetch_note_detail` → 取无水印视频 master_url 或图文原图。
- 视频号：把链接归一化成 `weixin.qq.com/sph/<token>` → `wechat_channels/v2/fetch_video_detail` → 得到加密直链 + `decode_key` → **纯 Python Isaac64 解密前 128KB** → 可播放 MP4（默认取最高清晰度 `xWT111`）。

## 免责声明 / Disclaimer

仅供学习与个人存档使用，请遵守各平台服务条款与版权规定，勿用于任何非法用途。请尊重原作者权益。

## 致谢 / Credits

- 数据接口：[TikHub.io](https://tikhub.io)
- 视频号解密基于 Isaac64 PRNG（算法作者 Bob Jenkins，公有领域），微信端 seeding 经真实样本验证的纯 Python 实现。

## License

[MIT](./LICENSE)
