#!/usr/bin/env bash
set -euo pipefail
cd /home/sandro/workspace_tools/video_studio
exec .venv/bin/python cli.py instagram-upload "$@"
