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
echo "[daily] [1/5] Rendering Hessen Aktuell News..."
"${STUDIO_DIR}/run_hessen_video.sh"

# 2. Hessen Aktuell Daily Jobs (DE)
echo "[daily] [2/5] Rendering Hessen Aktuell Jobs..."
"${STUDIO_DIR}/run_hessen_jobs_video.sh"

# 3. SmartSignalHub Daily Crypto News (EN)
LATEST_CRYPTO_JSON="$(ls -1 /home/sandro/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json 2>/dev/null | tail -n 1 || true)"
if [[ -n "${LATEST_CRYPTO_JSON}" && -f "${LATEST_CRYPTO_JSON}" ]]; then
  echo "[daily] [3/5] Rendering SmartSignalHub Crypto (${LATEST_CRYPTO_JSON})..."
  "${STUDIO_DIR}/run_video.sh" "${LATEST_CRYPTO_JSON}"
else
  echo "[daily] [3/5] Warning: No SmartSignalHub news_items_*.json found; skipping crypto video."
fi

# Release shared GPU lock once local GPU renders finish (uploads are network-only)
flock -u 8
exec 8>&-

# 4. Upload all pending videos to YouTube (MP4 + Title/Description + SRT + Thumbnail)
echo "[daily] [4/5] Uploading pending videos to YouTube (privacy=${PRIVACY})..."
"${STUDIO_DIR}/run_youtube_upload.sh" --all --privacy "${PRIVACY}"

# 5. Upload all pending videos to Facebook Pages as Reels (when tokens are configured)
FB_TOKENS_FILE="/mnt/s/Video_Studio/secrets/facebook_pages_tokens.json"
if [[ -f "${FB_TOKENS_FILE}" ]]; then
  echo "[daily] [5/6] Uploading pending videos to Facebook Pages (Reels)..."
  "${STUDIO_DIR}/run_facebook_upload.sh" --all || echo "[daily] Warning: Facebook Reels upload failed (YouTube upload already succeeded)."
  echo "[daily] [6/6] Uploading pending videos to linked Instagram Business accounts (Reels)..."
  "${STUDIO_DIR}/run_instagram_upload.sh" --all || echo "[daily] Warning: Instagram Reels upload failed (YouTube/Facebook already processed)."
else
  echo "[daily] [5/6] Skipping Facebook & Instagram Reels upload (tokens not configured yet at ${FB_TOKENS_FILE})."
fi

printf '%s\n' "${TODAY_ISO}" > "${MARKER_FILE}"

# Keep only the 14 newest daily log files
ls -1t "${LOG_DIR}"/daily_*.log 2>/dev/null | tail -n +15 | xargs -r rm -f --

echo "=== Daily Render & Multi-Platform Upload COMPLETE (${TODAY_ISO} $(date +%H:%M:%S)) ==="
