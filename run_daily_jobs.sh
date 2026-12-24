#!/usr/bin/env bash
set -euo pipefail

STUDIO_DIR="/home/sandro/workspace_tools/video_studio"
STATE_DIR="/mnt/s/Video_Studio/state"
LOG_DIR="${STATE_DIR}/daily_logs"
MARKER_FILE="${STATE_DIR}/last_daily_jobs_run.txt"
LOCK_FILE="/tmp/video_studio_daily_jobs.lock"
TODAY_ISO="$(date +%Y-%m-%d)"
PRIVACY="${YT_PRIVACY:-public}"
FORCE_RUN="0"

if [[ "${1:-}" == "--force" ]]; then
  FORCE_RUN="1"
fi

if [[ "${FORCE_RUN}" != "1" ]]; then
  if ! PYTHONPATH="${STUDIO_DIR}" python3 -m engine.schedule_guard; then
    echo "[daily-jobs] Non-publishing day (${TODAY_ISO}) — skipping. Pass --force to override."
    exit 0
  fi
fi

mkdir -p "${STATE_DIR}" "${LOG_DIR}"

exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[daily-jobs] Another Jobs video run is already active. Exiting."
  exit 0
fi

if [[ "${FORCE_RUN}" != "1" && -f "${MARKER_FILE}" ]]; then
  LAST_DAY="$(tr -d '[:space:]' < "${MARKER_FILE}" || true)"
  if [[ "${LAST_DAY}" == "${TODAY_ISO}" ]]; then
    echo "[daily-jobs] Already completed for ${TODAY_ISO} (${MARKER_FILE}). Pass --force to run again."
    exit 0
  fi
fi

LOG_FILE="${LOG_DIR}/daily_jobs_${TODAY_ISO}_$(date +%H%M%S).log"
exec > >(tee -a "${LOG_FILE}") 2>&1

echo "=== Hessen Aktuell Morning Jobs Video Run (${TODAY_ISO} $(date +%H:%M:%S)) ==="

# Acquire shared GPU lock during rendering so site_illustrator never competes for GTX 1070 VRAM
mkdir -p "${HOME}/.cache"
exec 8>"${HOME}/.cache/video_studio_gpu.lock"
flock 8

echo "[daily-jobs] [1/4] Rendering Hessen Aktuell Jobs (DE)..."
"${STUDIO_DIR}/run_hessen_jobs_video.sh"

flock -u 8
exec 8>&-

JOBS_MP4="/mnt/s/Video_Studio/output/hessen_jobs_animated/${TODAY_ISO}/hessen_jobs_${TODAY_ISO}_de_9x16.mp4"
if [[ ! -f "${JOBS_MP4}" ]]; then
  echo "[daily-jobs] Error: Expected rendered video not found at ${JOBS_MP4}"
  exit 1
fi

echo "[daily-jobs] [2/4] Uploading Jobs Short to YouTube (privacy=${PRIVACY})..."
YT_OK=1
"${STUDIO_DIR}/run_youtube_upload.sh" --channel hessen --video "${JOBS_MP4}" --privacy "${PRIVACY}" || {
  echo "[daily-jobs] Warning: YouTube upload failed — continuing with Facebook & Instagram Reels."
  YT_OK=0
}

FB_TOKENS_FILE="/mnt/s/Video_Studio/secrets/facebook_pages_tokens.json"
if [[ -f "${FB_TOKENS_FILE}" ]]; then
  echo "[daily-jobs] [3/4] Uploading Jobs Reel to Facebook Page..."
  "${STUDIO_DIR}/run_facebook_upload.sh" --page hessen --video "${JOBS_MP4}" || echo "[daily-jobs] Warning: Facebook Reel upload failed."
  echo "[daily-jobs] [4/4] Uploading Jobs Reel to Instagram (@hessenaktuellde)..."
  "${STUDIO_DIR}/run_instagram_upload.sh" --page hessen --video "${JOBS_MP4}" || echo "[daily-jobs] Warning: Instagram Reel upload failed."
fi

if [[ "${YT_OK}" == "1" ]]; then
  printf '%s\n' "${TODAY_ISO}" > "${MARKER_FILE}"
fi

ls -1t "${LOG_DIR}"/daily_jobs_*.log 2>/dev/null | tail -n +15 | xargs -r rm -f --

echo "=== Hessen Aktuell Morning Jobs Run COMPLETE (${TODAY_ISO} $(date +%H:%M:%S)) ==="
