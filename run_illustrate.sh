#!/usr/bin/env bash
set -euo pipefail
STUDIO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$STUDIO_DIR"
export HF_HUB_DISABLE_XET=1
export HF_HUB_DOWNLOAD_TIMEOUT=60
exec "$STUDIO_DIR/.venv/bin/python" -m engine.site_illustrator "$@"
