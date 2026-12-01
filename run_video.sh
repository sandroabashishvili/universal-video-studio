#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <path-to-news_items.json> [--format 9:16|16:9|1:1] [--count 3] [--preset auto] [--lang auto|de|en]"
  exit 1
fi

cd /home/sandro/workspace_tools/video_studio
exec nice -n 10 .venv/bin/python cli.py from-json "$@"
