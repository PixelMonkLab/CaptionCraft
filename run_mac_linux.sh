#!/usr/bin/env bash
# ==== CaptionCraft launcher for macOS / Linux ====
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "Setting up CaptionCraft for the first time..."
  python3 -m venv .venv || { echo "Python 3.10+ is required"; exit 1; }
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt || exit 1
fi
exec .venv/bin/python main.py "$@"
