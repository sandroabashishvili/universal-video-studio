# Video Studio — Daily Command Reference

Updated: 2026-12-20. All `bash` commands are intended for an Ubuntu/WSL terminal.
Run commands individually as needed; do not execute this file as a script.

- Main documentation & setup guide: [README.md](README.md)

> **Important:** Do not run two GPU video renders simultaneously in separate terminals (both use the 8 GB VRAM of `GTX 1070`). Chain runs sequentially with `&&` (all daily wrapper scripts also share `~/.cache/video_studio_gpu.lock`).

---

## 1. Quick Start — Latest Daily News & Jobs (Automatic)

**Hessen Aktuell — Daily Regional News** (auto-picks latest JSON, German + `kokoro:martin`):

```bash
~/workspace_tools/video_studio/run_hessen_video.sh
```

**Hessen Aktuell — Daily Public-Sector Jobs** (from `jobs_latest.json`, 3 distinct cities, >= 3 days until deadline, `kokoro:martin`):

```bash
~/workspace_tools/video_studio/run_hessen_jobs_video.sh
```

**Bitcoin Live Signals (codename: `smartsignalhub`) — Daily Crypto News** (auto-picks latest JSON, English + `kokoro:am_michael`):

```bash
~/workspace_tools/video_studio/run_video.sh "$(ls -1 ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json | tail -n 1)"
```

**Run all three sequentially (unattended):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh && ~/workspace_tools/video_studio/run_hessen_jobs_video.sh && ~/workspace_tools/video_studio/run_video.sh "$(ls -1 ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json | tail -n 1)"
```

---

## 2. Run With a Specific Input File (Auto-Detects Language & Brand)

```bash
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-20.json
~/workspace_tools/video_studio/run_video.sh ~/portfolio_projects/hessen_aktuell/shared/data/news/news_items_2026-12-20.json
```

---

## 3. Optional CLI Flags (Append to Any Run Command)

**Aspect ratio (`9:16` Shorts/Reels/TikTok, `16:9` YouTube, `1:1` Feed):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --format 16:9
~/workspace_tools/video_studio/run_hessen_video.sh --format 1:1
```

**Disable burned-in subtitles (still generates `.srt` for YouTube captions):**

```bash
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-20.json --no-subtitles
```

**Story count (default: `3`):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --count 4
```

**Dry test run ignoring history (does not skip seen stories or write `posted_history.json`):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --ignore-history
```

**Background music (`--music`, default: `auto` — loads from `S:\Video_Studio\music\`):**

```bash
# Voice-only (no background track):
~/workspace_tools/video_studio/run_hessen_video.sh --music none

# Explicit track:
~/workspace_tools/video_studio/run_hessen_video.sh --music /mnt/s/Video_Studio/music/hessen_news.mp3
```

*(If `S:\Video_Studio\music\` is empty, videos render cleanly with voice only. Files prefixed `hessen_` or `smartsignalhub_` rotate per channel; CC BY 4.0 attributions are read automatically from `S:\Video_Studio\music\attributions.json`.)*

**Automatic Visual Variety:**
- `engine/visual_style.py` and `remotion/src/layouts.tsx` rotate across 4 layouts (`broadcast_card`, `split_editorial`, `headline_kinetic`, `terminal_pulse`), 4 transitions, 2 subtitle styles (`kinetic`, `pill`), and a dedicated emerald career palette for Hessen Jobs.
- Frame 0 uses the #1 story illustration and hook headline.

**Specific date (`run_hessen_video.sh`):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --date 2026-12-20
```

**Voice override (`--voice`):**

```bash
# English voices (Kokoro-82M):
#   kokoro:am_michael  (male, default)
#   kokoro:af_heart    (female)
#   kokoro:am_adam     (male)
#   kokoro:af_sarah    (female)
#   piper:ryan_high    (Piper fallback)
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-20.json --voice kokoro:af_heart

# German voices:
#   kokoro:martin             (Kokoro-82M German, default)
#   piper:thorsten_emotional  (Piper fallback)
#   piper:thorsten_high
~/workspace_tools/video_studio/run_hessen_video.sh --voice piper:thorsten_emotional
```

**Force language or brand preset (default `auto` for both):**

```bash
# Translate & narrate English crypto news in German:
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-20.json --lang de --preset smartsignalhub
```

---

## 4. Running From Windows PowerShell

```powershell
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_hessen_video.sh
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_hessen_jobs_video.sh
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_video.sh /home/sandro/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-20.json
```

---

## 5. Output & State Layout (`S:\Video_Studio\`)

- **Rendered videos:**
  - `S:\Video_Studio\output\hessen_aktuell_animated\YYYY-MM-DD\`
  - `S:\Video_Studio\output\hessen_jobs_animated\YYYY-MM-DD\`
  - `S:\Video_Studio\output\smartsignalhub_animated\YYYY-MM-DD\`
- **Background music (optional royalty-free `.mp3`/`.wav`/`.m4a`):**
  - `S:\Video_Studio\music\`
- **Published story history (deduplication):**
  - `S:\Video_Studio\state\posted_history.json`
- **Local AI model cache:**
  - `S:\Video_Studio\models\`

Each `output/.../YYYY-MM-DD/` folder contains:
- `*.mp4` — final rendered video
- `*_thumbnail.png` — cover image for YouTube / Facebook / Instagram
- `*.srt` — synchronized subtitles
- `*_caption.txt` — title, description, sources, and hashtags
- `*_props.json` — full scene plan and timings
- `assets/` — generated AI illustrations, normalized `.wav` voiceovers, and optional music bed

---

## 6. Automated Publishing (YouTube, Facebook & Instagram)

### YouTube (`YouTube Data API v3`)

One-time OAuth setup per channel (tokens stored locally in `S:\Video_Studio\secrets\`, never committed):

```bash
~/workspace_tools/video_studio/run_youtube_upload.sh --auth hessen
~/workspace_tools/video_studio/run_youtube_upload.sh --auth smartsignalhub
```

Upload rendered daily clips (`--privacy public` by default; uploads `MP4`, metadata, `SRT`, and thumbnail):

```bash
# Dry-run check without uploading:
~/workspace_tools/video_studio/run_youtube_upload.sh --all --dry-run

# Upload latest clips (public):
~/workspace_tools/video_studio/run_youtube_upload.sh --all

# Private or scheduled upload (--publish-at UTC ISO-8601):
~/workspace_tools/video_studio/run_youtube_upload.sh --all --privacy private
~/workspace_tools/video_studio/run_youtube_upload.sh --channel hessen --video /mnt/s/Video_Studio/output/hessen_jobs_animated/YYYY-MM-DD/hessen_jobs_YYYY-MM-DD_de_9x16.mp4 --publish-at 2026-12-21T07:30:00Z

# Morning Hessen Jobs pipeline (10:00 WSL cron: render + YouTube + FB + IG):
~/workspace_tools/video_studio/run_daily_jobs.sh

# Evening full pipeline (19:00 Windows Task Scheduler: Hessen News + Crypto + YouTube/FB/IG):
~/workspace_tools/video_studio/run_daily_all.sh
~/workspace_tools/video_studio/run_daily_all.sh --force

# Local 16:9 WebP site illustrator (for Hessen & Crypto web portals):
~/workspace_tools/video_studio/run_illustrate.sh --help
```

### Facebook Pages Reels (`Meta Graph API v27.0`)

Page Access Tokens are stored locally in `S:\Video_Studio\secrets\facebook_pages_tokens.json`:

```bash
~/workspace_tools/video_studio/run_facebook_upload.sh --setup
~/workspace_tools/video_studio/run_facebook_upload.sh --verify
~/workspace_tools/video_studio/run_facebook_upload.sh --all --dry-run
~/workspace_tools/video_studio/run_facebook_upload.sh --all
```

### Instagram Business Reels (`Meta Graph API v27.0` + `rclone` temporary staging)

```bash
~/workspace_tools/video_studio/run_instagram_upload.sh --verify
~/workspace_tools/video_studio/run_instagram_upload.sh --all --dry-run
~/workspace_tools/video_studio/run_instagram_upload.sh --all
```

---

## 7. Remotion Visual Preview (Optional)

```bash
cd ~/workspace_tools/video_studio/remotion && npx remotion studio
```

Press `Ctrl+C` to stop the studio server.

---

## 8. Diagnostics & Quality Checks

Check GPU & free VRAM:

```bash
nvidia-smi
```

Run unit tests and TypeScript typecheck:

```bash
cd ~/workspace_tools/video_studio && .venv/bin/python -m unittest discover -s tests -v
cd ~/workspace_tools/video_studio && remotion/node_modules/.bin/tsc -p remotion/tsconfig.json --noEmit && echo "TSC_OK"
```

List the 10 most recent rendered MP4 files:

```bash
ls -lht /mnt/s/Video_Studio/output/*/*/*.mp4 2>/dev/null | head -n 10
```
