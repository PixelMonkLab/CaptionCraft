"""Per-user folders for models, settings and presets."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def app_data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / "CaptionCraft"
    d.mkdir(parents=True, exist_ok=True)
    return d


def models_dir() -> Path:
    d = Path(os.environ.get("CAPTIONCRAFT_MODELS", app_data_dir() / "models"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def user_presets_file() -> Path:
    return app_data_dir() / "style_presets.json"


def temp_dir() -> Path:
    d = app_data_dir() / "temp"
    d.mkdir(parents=True, exist_ok=True)
    return d
