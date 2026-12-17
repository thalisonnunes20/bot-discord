# Multifunctional Discord Bot (Music, Memes, Images and YouTube)

**English** | [Português (Brasil)](README.pt-BR.md)

Python-based Discord bot (`discord.py`) with voice channel audio streaming using DAVE end-to-end encryption (`davey`), interactive meme browser, Rule34 image search panel, and automatic YouTube video and livestream notifications.

This repository includes a `Dockerfile`, `docker-compose.yml`, and a GitHub Actions workflow that automatically builds and publishes multi-architecture images (`linux/amd64` and `linux/arm64`) to GitHub Container Registry (`ghcr.io`) for quick deployment and upgrades via Portainer.

---

## Table of Contents

1. [Features](#features)
2. [Environment Variables](#environment-variables)
3. [Where to Obtain Each Key and ID](#where-to-obtain-each-key-and-id)
4. [Portainer Installation (Recommended)](#portainer-installation-recommended)
5. [Docker Compose Installation (CLI)](#docker-compose-installation-cli)
6. [Local Execution (Development and Testing)](#local-execution-development-and-testing)
7. [Repository Structure](#repository-structure)

---

## Features

### 1. Music Player (`cogs/music.py`)
- **Persistent control panel** automatically created in `MUSIC_CHANNEL_ID`, clearing old bot messages to keep the channel tidy.
- **Direct link and playlist playback:** sending a YouTube video or playlist URL (in chat or via the search modal) enqueues and starts playing immediately with no extra prompts.
- **Text search with selection:** typing a song name (in chat or via the search modal) displays a dropdown menu with up to **5 results** so you can pick the exact track.
- **Full panel controls:** Previous, Pause/Resume, Skip, Stop and disconnect, Search modal, Shuffle queue, Repeat mode (off, current track, or full queue), and Volume (`10%` to `200%`).
- **Resilient extraction:** uses `yt-dlp` with `Deno` + `yt-dlp-ejs` for YouTube JS challenge solving, prioritizes HLS (`m3u8`) audio streams, and supports an optional `cookies.txt` file.

### 2. Meme Panel (`cogs/memes.py`)
- **Interactive panel** in `MEME_CHANNEL_ID` with automatic cleanup of user messages in the channel.
- **PT-BR and EN subreddits:** fetches from Reddit's JSON API (`hot`, weekly `top`, and `rising`) with automatic fallback to `meme-api.com`.
- **Controls:** New Meme, Random BR subreddit, Switch Subreddit (split into PT-BR and EN dropdowns), Like/Cringe counters, and a button to clear the anti-repeat history.

### 3. Image Panel (`cogs/images.py`)
- **Rule34 API integration** in `IMAGE_CHANNEL_ID`.
- **Tag modal:** dynamically change search tags or switch back to `random` mode.
- **Random pagination and recency filter:** avoids repetitive results by randomizing pages and filtering out the newest posts when enough results are available.

### 4. YouTube Notifications (`cogs/youtube.py`)
- **New videos (free RSS):** polls the channel RSS feed (`YOUTUBE_CHANNEL_ID`) every 3 minutes without consuming Google API quota.
- **Livestream detection:** checks the YouTube Data API v3 (`YOUTUBE_API_KEY`) on a configurable interval (`YOUTUBE_LIVE_CHECK_MINUTES`, default `15` minutes) to stay within the free daily quota, with an automatic 60-minute backoff if HTTP `403` or `429` occurs.
- **Persistence:** stores the last notified `video_id` in `youtube_cache.json` inside `/app/data` to prevent duplicate notifications across container restarts.

---

## Environment Variables

Modules whose channel ID is `0` or whose credentials are omitted remain inactive without affecting the rest of the bot.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DISCORD_TOKEN` | Yes | - | Discord bot token from the Discord Developer Portal. |
| `MUSIC_CHANNEL_ID` | No | `0` | Text channel ID where the music player panel is posted. |
| `MEME_CHANNEL_ID` | No | `0` | Text channel ID where the meme panel is posted. |
| `IMAGE_CHANNEL_ID` | No | `0` | Text channel ID where the image panel is posted. |
| `RULE34_USER_ID` | No | `""` | Rule34 account User ID (required for the images module). |
| `RULE34_API_KEY` | No | `""` | Full 128-character Rule34 API Key. |
| `YOUTUBE_API_KEY` | No | `""` | YouTube Data API v3 key (used for livestream detection). |
| `YOUTUBE_CHANNEL_ID` | No | `""` | Monitored YouTube channel ID (`UC...` format). |
| `YOUTUBE_NOTIFY_CHANNEL_ID` | No | `0` | Discord channel ID where video/live notifications are sent. |
| `YOUTUBE_LIVE_CHECK_MINUTES` | No | `15` | Interval in minutes between YouTube Data API live checks. |
| `BOT_ACTIVITY` | No | `Use o Chat de Comandos` | Text displayed in the bot's "Playing" status on Discord. |
| `LOG_LEVEL` | No | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| `YOUTUBE_CACHE_FILE` | No | `youtube_cache.json` | Video cache file path (in Docker: `/app/data/youtube_cache.json`). |
| `YOUTUBE_COOKIES_FILE` | No | `cookies.txt` | Optional YouTube cookies file path (in Docker: `/app/data/cookies.txt`). |
| `LOG_FILE` | No | `bot.log` | Rotating log file path, 5 MB x 3 backups (in Docker: `/app/data/bot.log`). |

---

## Where to Obtain Each Key and ID

### 1. Discord Bot Token and Permissions (`DISCORD_TOKEN`)
1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and click **New Application**.
2. Go to the **Bot** tab in the left sidebar.
3. Click **Reset Token** (or **View Token**) and copy the value into `DISCORD_TOKEN`.
4. On the same page, under **Privileged Gateway Intents**, enable all three options:
   - **Presence Intent**
   - **Server Members Intent**
   - **Message Content Intent**
5. Click **Save Changes**.
6. To invite the bot to your server:
   - Go to **OAuth2** -> **URL Generator**.
   - Under **Scopes**, select `bot`.
   - Under **Bot Permissions**, select `Administrator` (or specific permissions: read/send messages, manage messages, embed links, connect, and speak in voice channels).
   - Open the generated URL in your browser and add the bot to your server.

### 2. Discord Channel IDs (`MUSIC_CHANNEL_ID`, `MEME_CHANNEL_ID`, `IMAGE_CHANNEL_ID`, `YOUTUBE_NOTIFY_CHANNEL_ID`)
1. In Discord, open **User Settings** -> **Advanced**.
2. Enable **Developer Mode**.
3. Right-click the target channel in your server and click **Copy Channel ID**.
4. Repeat for each module you want to enable (use dedicated channels for music, memes, and images, as the bot clears user messages there to keep the control panel pinned).

### 3. Rule34 Credentials (`RULE34_USER_ID` and `RULE34_API_KEY`)
The Rule34 API requires authentication.
1. Create an account or log in at `rule34.xxx`.
2. Go to **My Account** -> **Options**.
3. Find **API Access Credentials** and generate or view your credentials.
4. You will see a string containing `&api_key=...&user_id=...`.
5. Copy **only the numeric ID** from `user_id` into `RULE34_USER_ID`.
6. Copy **all 128 characters** from `api_key` into `RULE34_API_KEY` (watch out for terminal line-wrapping when copying, as truncated keys return `Missing authentication`).

### 4. YouTube Data API v3 and Channel ID (`YOUTUBE_API_KEY` and `YOUTUBE_CHANNEL_ID`)
1. Open the [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Go to **APIs & Services** -> **Library**, search for **YouTube Data API v3**, and click **Enable**.
3. Go to **APIs & Services** -> **Credentials**, click **Create Credentials** -> **API key**, and copy it into `YOUTUBE_API_KEY`.
4. To get `YOUTUBE_CHANNEL_ID` (starts with `UC`):
   - Open the target YouTube channel in a browser, click **...more** on the description, and select **Share channel** -> **Copy channel ID**.
   - If you only want free RSS new-video notifications (without livestream checks), set `YOUTUBE_CHANNEL_ID` and `YOUTUBE_NOTIFY_CHANNEL_ID` and leave `YOUTUBE_API_KEY` empty.

### 5. YouTube Cookies (Optional - `cookies.txt`)
If your VPS IP triggers YouTube bot verification ("Sign in to confirm you're not a bot"):
1. Install a browser extension such as **Get cookies.txt LOCALLY**.
2. Sign in to YouTube in a dedicated/incognito session.
3. Export cookies in Netscape format as `cookies.txt`.
4. Place the file inside the host directory mapped to `/app/data/cookies.txt` and restart the container.

---

## Portainer Installation (Recommended)

The Docker image is automatically built by GitHub Actions on every push to `main` and published to:

`ghcr.io/thalisonnunes20/bot-music-discord:latest`

### Step 1: Ensure Access to the GHCR Image
Newly created GitHub Packages may default to **Private** visibility.
- **Option A (Simplest - Make the package public):**
  1. On GitHub, open your profile -> **Packages** -> `bot-music-discord`.
  2. Click **Package settings** -> **Change visibility** -> **Public**.
- **Option B (Keep it private):**
  1. Create a GitHub **Personal Access Token (classic)** with the `read:packages` scope.
  2. In Portainer, go to **Registries** -> **Add registry** -> **Custom registry**, enter URL `ghcr.io`, your GitHub username, and the token.

### Step 2: Create the Stack in Portainer
1. In Portainer, select your environment -> **Stacks** -> **Add stack**.
2. Give it a name (e.g., `bot-music-discord`) and choose **Web editor**.
3. Paste the following YAML:

```yaml
services:
  bot:
    image: ghcr.io/thalisonnunes20/bot-music-discord:latest
    container_name: bot-music-discord
    restart: unless-stopped
    environment:
      - DISCORD_TOKEN=${DISCORD_TOKEN}
      - MUSIC_CHANNEL_ID=${MUSIC_CHANNEL_ID:-0}
      - MEME_CHANNEL_ID=${MEME_CHANNEL_ID:-0}
      - IMAGE_CHANNEL_ID=${IMAGE_CHANNEL_ID:-0}
      - RULE34_USER_ID=${RULE34_USER_ID:-}
      - RULE34_API_KEY=${RULE34_API_KEY:-}
      - YOUTUBE_API_KEY=${YOUTUBE_API_KEY:-}
      - YOUTUBE_CHANNEL_ID=${YOUTUBE_CHANNEL_ID:-}
      - YOUTUBE_NOTIFY_CHANNEL_ID=${YOUTUBE_NOTIFY_CHANNEL_ID:-0}
      - YOUTUBE_LIVE_CHECK_MINUTES=${YOUTUBE_LIVE_CHECK_MINUTES:-15}
      - BOT_ACTIVITY=${BOT_ACTIVITY:-Use o Chat de Comandos}
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
      - YOUTUBE_CACHE_FILE=/app/data/youtube_cache.json
      - YOUTUBE_COOKIES_FILE=/app/data/cookies.txt
      - LOG_FILE=/app/data/bot.log
    volumes:
      - bot_data:/app/data
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"

volumes:
  bot_data:
```

> Note on volumes: the YAML above uses the named volume `bot_data` so it deploys directly from Portainer's Web Editor without relative-path issues. If you want easy host access to `cookies.txt` and `bot.log` in a fixed folder (such as `/opt/bot-music-discord/data`), replace `bot_data:/app/data` with `/opt/bot-music-discord/data:/app/data` and remove the trailing `volumes:` block.

### Step 3: Set Environment Variables in Portainer
You do not need to create a `.env` file on the server.
1. Directly below the YAML editor, under **Environment variables**, click **Add an environment variable** (or **Advanced mode** to paste them all at once).
2. Add `DISCORD_TOKEN` and the variables for the modules you want to enable.
3. Click **Deploy the stack**.

### Updating via Portainer
- Whenever new code is pushed or you want a newer `yt-dlp` release (by manually triggering the **Build and Publish Docker Image** workflow under GitHub **Actions**):
  1. Wait for the GitHub workflow to finish.
  2. In Portainer, open the stack -> **Editor** -> enable **Pull and redeploy** (or click **Update the stack** with **Re-pull image and redeploy** checked).

---

## Docker Compose Installation (CLI)

If you prefer running via command line on a Linux server:

```bash
git clone https://github.com/thalisonnunes20/bot-music-discord.git
cd bot-music-discord
cp .env.example .env
nano .env
```

Fill in your credentials in `.env` and start the container using the prebuilt GHCR image:

```bash
docker compose pull
docker compose up -d
```

To follow logs:

```bash
docker compose logs -f
```

To upgrade to the latest image:

```bash
docker compose pull && docker compose up -d
```

*(If you want to build the image locally instead of pulling from GHCR, replace `image: ...` with `build: .` in `docker-compose.yml` and run `docker compose up -d --build`.)*

---

## Local Execution (Development and Testing)

### Prerequisites
- Python 3.12+
- FFmpeg available in `PATH`
- Deno (recommended) or Node.js 22+ available in `PATH` (required by `yt-dlp-ejs`)
- On bare-metal Linux: `libopus0` and `ffmpeg` (`apt install ffmpeg libopus0`)

### Setup

```bash
git clone https://github.com/thalisonnunes20/bot-music-discord.git
cd bot-music-discord

python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your test credentials and run:

```bash
python bot.py
```

---

## Repository Structure

```text
.
├── .github/
│   └── workflows/
│       └── docker.yml      # Automated GHCR Docker build and push
├── cogs/
│   ├── __init__.py
│   ├── images.py           # Image search module (Rule34)
│   ├── memes.py            # Meme browser module (Reddit / meme-api)
│   ├── music.py            # Music player module (yt-dlp + FFmpeg + DAVE)
│   └── youtube.py          # Video (RSS) and livestream (API v3) monitor
├── .dockerignore
├── .env.example            # Environment variable template (no secrets)
├── .gitignore
├── bot.py                  # Entry point, intents, logging, and cog loader
├── docker-compose.yml      # Portainer and Docker Compose stack definition
├── Dockerfile              # Python 3.12 + FFmpeg + libopus0 + Deno image
├── LICENSE
├── README.md               # English documentation
├── README.pt-BR.md         # Portuguese (Brazil) documentation
└── requirements.txt
```
