#!/usr/bin/env bash
# ==== Build a standalone CaptionCraft app (macOS .app / Linux folder) ====
cd "$(dirname "$0")"
[ -f .venv/.installed ] || bash ./run_mac_linux.sh --setup-only
.venv/bin/python -m pip install -r requirements.txt pyinstaller
.venv/bin/pyinstaller --noconfirm --clean CaptionCraft.spec
echo "Done. Output in dist/"
