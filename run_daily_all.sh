#!/usr/bin/env bash
set -euo pipefail

STUDIO_DIR="/home/sandro/workspace_tools/video_studio"
STATE_DIR="/mnt/s/Video_Studio/state"
LOG_DIR="${STATE_DIR}/daily_logs"
MARKER_FILE="${STATE_DIR}/last_daily_run.txt"
LOCK_FILE="/tmp/video_studio_daily.lock"
TODAY_ISO="$(date +%Y-%m-%d)"
PRIVACY="${YT_PRIVACY:-public}"
FORCE_RUN="0"

if [[ "${1:-}" == "--force" ]]; then
  FORCE_RUN="1"
fi

if [[ "${FORCE_RUN}" != "1" ]]; then
  if ! PYTHONPATH="${STUDIO_DIR}" python3 -m engine.schedule_guard; then
    echo "[daily] Non-publishing day (${TODAY_ISO}) — skipping all daily video renders. Pass --force to override."
    exit 0
  fi
fi

mkdir -p "${STATE_DIR}" "${LOG_DIR}"

exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[daily] Another Video Studio daily run is already active. Exiting."
  exit 0
fi

if [[ "${FORCE_RUN}" != "1" && -f "${MARKER_FILE}" ]]; then
  LAST_DAY="$(tr -d '[:space:]' < "${MARKER_FILE}" || true)"
  if [[ "${LAST_DAY}" == "${TODAY_ISO}" ]]; then
    echo "[daily] Already completed for ${TODAY_ISO} (${MARKER_FILE}). Pass --force to run again."
    exit 0
  fi
fi

LOG_FILE="${LOG_DIR}/daily_${TODAY_ISO}_$(date +%H%M%S).log"
exec > >(tee -a "${LOG_FILE}") 2>&1

echo "=== Universal Video Studio Daily Run (${TODAY_ISO} $(date +%H:%M:%S)) ==="

# Acquire shared GPU lock during rendering so site_illustrator never competes for GTX 1070 VRAM
mkdir -p "${HOME}/.cache"
exec 8>"${HOME}/.cache/video_studio_gpu.lock"
flock 8

# 1. Hessen Aktuell Daily News (DE)
echo "[daily] [1/6] Rendering Hessen Aktuell News..."
"${STUDIO_DIR}/run_hessen_video.sh"

# 2. Hessen Aktuell Daily Jobs (DE) — runs at 10:00 via cron; fallback here ONLY if 10:00 was missed
JOBS_MARKER="${STATE_DIR}/last_daily_jobs_run.txt"
JOBS_MP4="/mnt/s/Video_Studio/output/hessen_jobs_animated/${TODAY_ISO}/hessen_jobs_${TODAY_ISO}_de_9x16.mp4"
JOBS_FALLBACK_RENDERED="0"
if [[ -f "${JOBS_MP4}" ]] || { [[ -f "${JOBS_MARKER}" ]] && [[ "$(tr -d '[:space:]' < "${JOBS_MARKER}" || true)" == "${TODAY_ISO}" ]]; }; then
  echo "[daily] [2/6] Hessen Aktuell Jobs already completed earlier today (${TODAY_ISO}) — skipping evening render."
else
  echo "[daily] [2/6] Morning Jobs run was missed — rendering fallback Hessen Aktuell Jobs (will schedule YouTube for 08:30 tomorrow)..."
  "${STUDIO_DIR}/run_hessen_jobs_video.sh"
  JOBS_FALLBACK_RENDERED="1"
fi

# 3. SmartSignalHub Daily Crypto News (EN)
LATEST_CRYPTO_JSON="$(ls -1 /home/sandro/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json 2>/dev/null | tail -n 1 || true)"
if [[ -n "${LATEST_CRYPTO_JSON}" && -f "${LATEST_CRYPTO_JSON}" ]]; then
  echo "[daily] [3/6] Rendering SmartSignalHub Crypto (${LATEST_CRYPTO_JSON})..."
  "${STUDIO_DIR}/run_video.sh" "${LATEST_CRYPTO_JSON}"
else
  echo "[daily] [3/6] Warning: No SmartSignalHub news_items_*.json found; skipping crypto video."
fi

# Release shared GPU lock once local GPU renders finish (uploads are network-only)
flock -u 8
exec 8>&-

# 4a. If Jobs ran as an evening fallback, upload it FIRST scheduled for 08:30 tomorrow so it never collides with 19:20 News
YT_UPLOAD_OK=1
if [[ "${JOBS_FALLBACK_RENDERED}" == "1" && -f "${JOBS_MP4}" ]]; then
  NEXT_MORNING_UTC="$(python3 -c 'from datetime import datetime, timedelta; from zoneinfo import ZoneInfo; tz=ZoneInfo("Europe/Berlin"); t=(datetime.now(tz)+timedelta(days=1)).replace(hour=8,minute=30,second=0,microsecond=0); print(t.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ"))')"
  echo "[daily] [4a/6] Scheduling fallback Jobs Short on YouTube for ${NEXT_MORNING_UTC} (08:30 Berlin)..."
  "${STUDIO_DIR}/run_youtube_upload.sh" --channel hessen --video "${JOBS_MP4}" --publish-at "${NEXT_MORNING_UTC}" || {
    echo "[daily] Warning: Scheduled Jobs YouTube upload failed."
    YT_UPLOAD_OK=0
  }
fi

# 4b. Upload remaining pending videos (News + Crypto) to YouTube immediately
echo "[daily] [4/6] Uploading pending videos to YouTube (privacy=${PRIVACY})..."
"${STUDIO_DIR}/run_youtube_upload.sh" --all --privacy "${PRIVACY}" || {
  echo "[daily] Warning: YouTube upload failed — continuing with Facebook & Instagram Reels."
  YT_UPLOAD_OK=0
}

# 5. Upload all pending videos to Facebook Pages as Reels (when tokens are configured)
FB_TOKENS_FILE="/mnt/s/Video_Studio/secrets/facebook_pages_tokens.json"
if [[ -f "${FB_TOKENS_FILE}" ]]; then
  echo "[daily] [5/6] Uploading pending videos to Facebook Pages (Reels)..."
  "${STUDIO_DIR}/run_facebook_upload.sh" --all || echo "[daily] Warning: Facebook Reels upload failed (continuing with Instagram)."
  echo "[daily] [6/6] Uploading pending videos to linked Instagram Business accounts (Reels)..."
  "${STUDIO_DIR}/run_instagram_upload.sh" --all || echo "[daily] Warning: Instagram Reels upload failed."
else
  echo "[daily] [5/6] Skipping Facebook & Instagram Reels upload (tokens not configured yet at ${FB_TOKENS_FILE})."
fi

if [[ "${YT_UPLOAD_OK}" == "1" ]]; then
  printf '%s\n' "${TODAY_ISO}" > "${MARKER_FILE}"
else
  echo "[daily] Note: Marker ${MARKER_FILE} not updated because YouTube upload failed."
fi

# Keep only the 14 newest daily log files
ls -1t "${LOG_DIR}"/daily_*.log 2>/dev/null | tail -n +15 | xargs -r rm -f --

echo "=== Daily Render & Multi-Platform Upload COMPLETE (${TODAY_ISO} $(date +%H:%M:%S)) ==="
