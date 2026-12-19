# Universal Video Studio (`~/workspace_tools/video_studio`)

[![CI](https://github.com/sandroabashishvili/universal-video-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/sandroabashishvili/universal-video-studio/actions/workflows/ci.yml)

100% local, zero-API-key automated short-form video studio for `Hessen Aktuell`, `Bitcoin Live Signals`, and custom presets (project code: MIT; local open-weight models follow their respective licenses: Kokoro-82M Apache-2.0, Gemma 3 Terms of Use, Realistic Vision OpenRAIL-M).

- Personal daily command cheat-sheet (Georgian): [COMMANDS.md](COMMANDS.md)

## System Architecture

```mermaid
flowchart LR
    A["Daily Feeds (JSON)<br/>Hessen News · Jobs · Crypto"] --> B["Selection & Dedup<br/>Cross-day History · Filters"]
    B --> C["Local LLM Director<br/>Ollama (gemma3:12b)<br/>DE/EN Script + Visual Prompts"]
    C --> D["Local GPU Illustrator<br/>SD 1.5 Realistic Vision<br/>GTX 1070 + flock GPU Lock"]
    C --> E["Local Neural TTS & Audio<br/>Kokoro-82M + FFmpeg<br/>Channel Music Pool"]
    D --> F["Remotion EGL Renderer<br/>4 Rotating Layouts · Hook-First<br/>MP4 · SRT · Thumbnail · Caption"]
    E --> F
    F --> G["Multi-Platform Publishers<br/>YouTube Shorts · FB Reels · IG Reels"]
```

## Quick Start (Ubuntu / WSL)

```bash
# Auto-detect language & brand preset from any news_items_*.json file:
~/workspace_tools/video_studio/run_video.sh ~/portfolio_projects/hessen_aktuell/shared/data/news/news_items_2026-12-02.json
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-02.json

# Latest Hessen Aktuell daily news automatically:
~/workspace_tools/video_studio/run_hessen_video.sh

# Latest Hessen Aktuell public-sector job openings (3 distinct cities, active deadlines):
~/workspace_tools/video_studio/run_hessen_jobs_video.sh

# Optional flags (aspect ratio, subtitles, background music, history override):
~/workspace_tools/video_studio/run_video.sh <input.json> --format 16:9 --count 3
~/workspace_tools/video_studio/run_video.sh <input.json> --no-subtitles --music none
~/workspace_tools/video_studio/run_hessen_video.sh --ignore-history
```

> **GPU Note:** Do not run two video renders concurrently — both share the GTX 1070 8 GB VRAM. Chain multiple renders sequentially with `&&`.

## Outputs per Render (`S:\Video_Studio\output\<preset>_animated\YYYY-MM-DD\`)

- `*.mp4` — Rendered animated video (bright Frame 0 cover hook, TikTok/Reels/Shorts safe zone)
- `*_thumbnail.png` — High-contrast standalone cover image
- `*.srt` — Synchronized master subtitles (ready for YouTube auto-translation)
- `*_caption.txt` — Ready-to-paste title, description, source attribution, and hashtags
- `*_props.json` — Complete Remotion timeline, script, and word-level timing metadata
- `assets/` — Generated AI illustrations, mastered `.wav` voiceovers, and staged music track (if used)

## Storage Layout

- **Source code, presets, adapters, tests (tracked in private `workspace-tools` repo):** `~/workspace_tools/video_studio/`
- **Local AI models (stored on `S:\`, excluded from Git & backups):**
  - TTS models: `S:\Video_Studio\models\tts\` (`/mnt/s/Video_Studio/models/tts/`)
  - Image model cache (`HF_HOME`): `S:\Video_Studio\models\hf_cache\` (`/mnt/s/Video_Studio/models/hf_cache/`)
- **Optional royalty-free background music (`--music auto`):** `S:\Video_Studio\music\` (`/mnt/s/Video_Studio/music/`, channel-prefixed `hessen_*.mp3` / `smartsignalhub_*.mp3` with automatic daily rotation and optional CC-BY credits via `attributions.json`)
- **Daily Visual Diversity (`engine/visual_style.py` + `remotion/src/layouts.tsx`):** Automatically rotates across 4 distinct Remotion layouts (`broadcast_card`, `split_editorial`, `headline_kinetic`, `terminal_pulse`), 4 scene transitions, 2 subtitle styles (`kinetic`, `pill`), unique Frame-0 story hook covers, and channel-distinct color palettes (including a dedicated emerald career palette for Hessen Jobs).
- **Cross-day story & upload history (prevents repeat coverage & duplicate uploads):**
  - `S:\Video_Studio\state\posted_history.json`
  - `S:\Video_Studio\state\youtube_upload_history.json`
  - `S:\Video_Studio\state\facebook_upload_history.json`
  - `S:\Video_Studio\state\instagram_upload_history.json`
- **OAuth / API secrets (strictly outside Git & backups):** `S:\Video_Studio\secrets\` (`youtube_client_secret.json`, `youtube_token_*.json`, `facebook_pages_tokens.json`)
- **Channel branding assets:** `S:\Video_Studio\branding\`
- **Rendered videos:** `S:\Video_Studio\output\` (`/mnt/s/Video_Studio/output/`)
- **Automated Multi-Time Publishing (`run_daily_jobs.sh` @ 10:00 & `run_daily_all.sh` @ 19:00):**
  - **10:00 (WSL cron):** Renders `Hessen Aktuell · Jobs` (using shared `~/.cache/video_studio_gpu.lock`) and publishes to YouTube Shorts, Facebook Reels, and Instagram Reels.
  - **19:00 (Windows Task Scheduler):** Renders `Hessen Aktuell · News` and `Bitcoin Live Signals · Crypto`, publishing to YouTube Shorts (`publisher/youtube_uploader.py`, Data API v3, SRT + custom thumbnail + optional `--publish-at` scheduling), native Facebook Reels (`publisher/facebook_uploader.py`, Meta Graph API, never-expiring Page tokens), and Instagram Business Reels (`publisher/instagram_uploader.py`). If the morning Jobs run was missed, `19:00` renders it as a fallback and schedules YouTube release for `08:30` the next morning via `--publish-at`.
- **Shared Editorial Web Illustrator (`engine/site_illustrator.py` / `run_illustrate.sh`):** Generates story-matched `16:9` (`768×432`) WebP editorial illustrations for static websites (`Hessen Aktuell` and `Bitcoin Live Signals`) using the same local GPU lock and cross-day WebP cache reuse.

## Approved Local Models

1. **German TTS (default):** `Kokoro-82M ONNX German Martin` (`kokoro:martin`, pinned Hugging Face revision, official German normalizer, `0.28s` sentence pauses, `speed=1.10`, FFmpeg broadcast EQ/loudnorm; `piper:thorsten_emotional` available as fallback)
2. **English TTS (default):** `Kokoro-82M ONNX v1.0` (`kokoro:am_michael`, `kokoro:af_heart`, `kokoro:am_adam`, `kokoro:af_sarah` — CPU, 0 VRAM)
3. **Local AI Illustrator (GTX 1070 8 GB, Pascal `sm_61`):** `SG161222/Realistic_Vision_V5.1_noVAE` paired with `stabilityai/sd-vae-ft-mse` (pinned Hugging Face revisions, `diffusers==0.31.0`, `torch==2.5.1+cu124`, `float32`, `24 steps`, `CFG 6.0`, attention & VAE slicing)
4. **Local Scriptwriter:** `Ollama` (`gemma3:12b`, auto-started on demand via newest local Ollama binary and unloaded via `keep_alive=0`)
5. **Video Renderer:** `Remotion` (`remotion/`, `--gl=egl`)

## Clean Setup / Disaster Recovery

```bash
cd /home/sandro/workspace_tools/video_studio
python3 -m venv .venv
.venv/bin/pip install --no-cache-dir -r requirements.txt
.venv/bin/pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cu124
.venv/bin/pip install --no-cache-dir "huggingface-hub>=0.25.0,<1.0" diffusers==0.31.0 transformers==4.46.3 accelerate==1.1.1 safetensors
cd remotion && npm ci
```

On first run, required TTS and image models download automatically into `/mnt/s/Video_Studio/models/`.

## Verification & Quality Checks

```bash
cd ~/workspace_tools/video_studio && .venv/bin/python -m unittest discover -s tests -v
cd ~/workspace_tools/video_studio && remotion/node_modules/.bin/tsc -p remotion/tsconfig.json --noEmit
cd ~/workspace_tools/code_quality && bash scripts/run_full.sh --project video-studio
```
