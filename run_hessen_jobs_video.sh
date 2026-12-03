#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec nice -n 10 .venv/bin/python cli.py hessen-jobs-animated "$@"
