---
title: EmojiTitle Studio Bot
emoji: ✨
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
---

# EmojiTitle Studio Bot (አማርኛ + English)

A **free, unlimited** Telegram bot that creates `@EmojiTitleBot`-style **Custom Emoji title banners, letter packs, badges, and photo-grid emoji packs** — supporting both **Static PNG (`100×100`)** and **Animated VP9 WebM with true transparency (`100×100`, 30 fps, 2.0 s loop, ≤ 256 KB)** — plus full **Amharic (አማርኛ) & English** rendering with automatic per-character font fallback.

No external `ffmpeg` binary is required (PyAV bundles `libvpx-vp9`).

---

## Features

- **3 Modes:**
  - **Title Banner** — splits wide phrases (e.g. `CASH BA CASH`, `ሰላም ኢትዮጵያ`) seamlessly across multiple `100×100` custom emojis.
  - **Per Letter** — creates one custom emoji per unique character.
  - **Single Badge (`1×1`)** — compact emblem for `VIP`, `ET`, `NEW`, symbols, etc.
- **8 Styles:** Pill Banner, Clean Text, Neon Glow, 3D Block, Bold Outline, Gold Frame (Luxury), Glass Badge, and Adaptive Color (`needs_repainting=True`).
- **10 Color Palettes + Custom Hex:** send `#10B981` or gradient `#FF5500-#FFD700`.
- **6 Seamless Animated WebM Effects:** Shimmer, Glow Pulse, Wave, RGB Cycle, Pop Reveal, Glitch.
- **8 Font Presets + Auto Amharic Fallback:** mix English + Amharic (e.g. `CASH ገንዘብ`) with zero missing-glyph boxes.
- **Photo-to-Emoji Grid Splitter:** send any photo → choose `2×1`, `3×1`, `4×1`, `5×1`, `2×2`, `3×2`, `4×2`, or `3×3`.
- **Pack Management (`/my_emoji`):** view links, append new titles into existing packs (up to Telegram's 200-emoji cap), or delete packs.
- **Bilingual UI:** switch instantly between **አማርኛ** and **English** in `/settings`.
- **Zero Bot Limits:** no credits, no paywall, no daily quota, no forced channel joins. *(Telegram's own limits apply: rate limit / FloodWait handled automatically, 200 emojis max per pack, and Telegram Premium is required for users to send custom emojis in chats.)*

---

## Quick Start (Windows)

1. Open `@BotFather` on Telegram → send `/newbot` → copy your **Bot Token**.
2. Copy `.env.example` to `.env` and paste your token:
   ```env
   BOT_TOKEN=1234567890:AAF...
   ```
3. Run `start.bat` (or from PowerShell):
   ```powershell
   & "$env:LocalAppData\Programs\Python\Python311\python.exe" run.py
   ```
4. Open your bot on Telegram → `/start` → send `CASH BA CASH` or `ሰላም ኢትዮጵያ`!

> If installing dependencies on a fresh machine:
> ```bash
> pip install -r requirements.txt
> ```

---

## Free Cloud Deployment (Hugging Face Spaces / Render / Docker)

### Hugging Face Spaces (Docker — 16 GB RAM Free, No Card!)
1. Go to https://huggingface.co/new-space → choose **Docker** (Blank), **CPU basic (Free)**.
2. In your Space **Settings → Variables and secrets**, add a **Secret**:
   - Name: `BOT_TOKEN`
   - Value: your token from `@BotFather`
3. Upload this repo's files (or connect/mirror from GitHub `abdulhafizabdulmejid1/emoji-title-bot`) — the Space builds automatically, runs `python run.py`, listens on port `7860`, and your bot goes live!

### Render (Docker Free tier)
Push this folder to a GitHub repo, create a Blueprint on Render using `render.yaml`, and add `BOT_TOKEN` in Environment Variables. The built-in `/health` HTTP endpoint binds to `$PORT` automatically.

### Docker / VPS
The container runs as non-root UID `1000`. Prepare the host bind-mount directory (and any existing SQLite DB) so UID `1000` can write to it before starting:
```bash
mkdir -p data && sudo chown -R 1000:1000 data
docker build -t emoji-title-bot .
docker run -d --restart unless-stopped --env-file .env -v $(pwd)/data:/app/data emoji-title-bot
```
- Note: On ephemeral free-tier filesystems, configure Supabase Postgres (`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`) so users, packs, referrals, and image-draft `file_id`s persist across restarts. Telegram also keeps all created emoji packs permanently on Telegram's servers.

---

## Run Automated Tests

```powershell
& "$env:LocalAppData\Programs\Python\Python311\python.exe" tests\test_renderer.py
```
Outputs a visual `contact_sheet.png` and `preview_shimmer.gif` in `tests/_out/`.
