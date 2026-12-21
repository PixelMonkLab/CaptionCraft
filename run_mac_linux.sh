#!/usr/bin/env bash
# ==== CaptionCraft launcher for macOS / Linux ====
cd "$(dirname "$0")"

# Find a suitable Python (3.10 - 3.13). macOS's built-in python3 is often 3.9 - too old.
PY=""
for c in python3.12 python3.11 python3.13 python3.10 \
         /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
         /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3; do
  if command -v "$c" >/dev/null 2>&1; then
    if "$c" -c 'import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)' 2>/dev/null; then
      PY="$c"; break
    fi
  fi
done
if [ -z "$PY" ]; then
  # No suitable Python: fetch a private Python 3.12 with "uv" (no admin password needed)
  echo "Python 3.10-3.13 not found ($(python3 --version 2>/dev/null || echo 'no python3'))."
  echo "Downloading a private Python 3.12 for CaptionCraft (one time, ~30 MB)..."
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh || true
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  fi
  if command -v uv >/dev/null 2>&1 && uv python install 3.12; then
    PY="$(uv python find 3.12)"
  fi
fi
if [ -z "$PY" ]; then
  echo "ERROR: Could not get Python 3.12 automatically."
  echo "Install it from https://www.python.org/downloads/macos/ and run this again."
  read -r -p "Press Enter to close..." _
  exit 1
fi

# Re-create the environment if it was made with a wrong Python version
if [ -x ".venv/bin/python" ] && ! .venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3,10) else 1)' 2>/dev/null; then
  rm -rf .venv
fi
if [ ! -f ".venv/.installed" ]; then
  echo "Setting up CaptionCraft for the first time with $("$PY" --version) ..."
  "$PY" -m venv .venv || { echo "Could not create environment"; exit 1; }
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt || { echo "Install failed - see the error above"; read -r -p "Press Enter..." _; exit 1; }
  touch .venv/.installed
fi
[ "$1" = "--setup-only" ] && exit 0
exec .venv/bin/python main.py "$@"
