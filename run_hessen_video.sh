#!/usr/bin/env bash
set -euo pipefail

cd /home/sandro/workspace_tools/video_studio
exec nice -n 10 .venv/bin/python cli.py hessen-animated "$@"
