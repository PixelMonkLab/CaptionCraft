"""Self-update from GitHub.

* Running from source (run_mac_linux.sh / run_windows.bat): downloads the latest
  code from the `main` branch, replaces the app files, installs any new
  requirements and restarts.
* Running as a built app (.app / .exe): opens the latest Release download page.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Optional, Tuple

from . import __version__

REPO = "PixelMonkLab/CaptionCraft"
BRANCH = "main"
VERSION_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/captioncraft/__init__.py"
ZIP_URL = f"https://github.com/{REPO}/archive/refs/heads/{BRANCH}.zip"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
CHANGELOG_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/CHANGELOG.md"

# never overwritten / deleted by an update
KEEP = {".venv", ".git", "dist", "build", "__pycache__", ".DS_Store"}

APP_DIR = Path(__file__).resolve().parent.parent


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _ctx():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _get(url: str, timeout: float = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "CaptionCraft-Updater",
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return r.read()


def _vtuple(v: str) -> Tuple[int, ...]:
    """'1.2.3' -> (1,2,3,1,0); '1.2.3-beta.4' -> (1,2,3,0,4). Finals sort after betas."""
    v = v.strip().lstrip("vV")
    main, _, pre = v.partition("-")
    nums = [int(x) for x in re.findall(r"\d+", main)[:3]]
    nums += [0] * (3 - len(nums))
    if pre:
        pn = re.findall(r"\d+", pre)
        return (*nums, 0, int(pn[0]) if pn else 0)
    return (*nums, 1, 0)


def latest_version() -> str:
    text = _get(VERSION_URL, 10).decode("utf-8", "replace")
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)', text)
    if not m:
        raise RuntimeError("Could not read the version on GitHub.")
    return m.group(1)


def check() -> Tuple[bool, str]:
    """Returns (update_available, latest_version)."""
    latest = latest_version()
    return _vtuple(latest) > _vtuple(__version__), latest


def changelog_for(version: str) -> str:
    try:
        text = _get(CHANGELOG_URL, 10).decode("utf-8", "replace")
    except Exception:
        return ""
    m = re.search(rf"##\s*v?{re.escape(version)}.*?\n(.*?)(?=\n##\s|\Z)", text, re.S)
    return m.group(1).strip() if m else ""


def can_self_update() -> bool:
    return not is_frozen() and os.access(APP_DIR, os.W_OK) and (APP_DIR / "main.py").exists()


def apply_update(status: Callable[[str], None] = lambda s: None) -> bool:
    """Download main.zip and replace the app files. Returns True if requirements changed."""
    if not can_self_update():
        raise RuntimeError("This copy can't update itself. Download the new version from GitHub.")
    status("Downloading the latest version...")
    data = _get(ZIP_URL, 120)
    status("Installing update...")
    old_req = (APP_DIR / "requirements.txt").read_text(encoding="utf-8") \
        if (APP_DIR / "requirements.txt").exists() else ""
    tmp = Path(tempfile.mkdtemp(prefix="cc_update_"))
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            z.extractall(tmp)
        roots = [p for p in tmp.iterdir() if p.is_dir()]
        if len(roots) != 1 or not (roots[0] / "main.py").exists():
            raise RuntimeError("Downloaded update looks invalid.")
        src = roots[0]
        # replace the python package completely (removes deleted modules)
        pkg = APP_DIR / "captioncraft"
        new_pkg = src / "captioncraft"
        backup = APP_DIR / ".captioncraft_old"
        shutil.rmtree(backup, ignore_errors=True)
        if pkg.exists():
            pkg.rename(backup)
        try:
            shutil.copytree(new_pkg, pkg)
        except Exception:
            if backup.exists():
                shutil.rmtree(pkg, ignore_errors=True)
                backup.rename(pkg)
            raise
        shutil.rmtree(backup, ignore_errors=True)
        # copy everything else (scripts, assets, README...)
        for item in src.iterdir():
            if item.name in KEEP or item.name == "captioncraft":
                continue
            dst = APP_DIR / item.name
            if item.is_dir():
                shutil.copytree(item, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dst)
        for sh in list(APP_DIR.glob("*.sh")) + list(APP_DIR.glob("*.command")):
            try:
                sh.chmod(0o755)
            except OSError:
                pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    new_req = (APP_DIR / "requirements.txt").read_text(encoding="utf-8")
    if new_req != old_req:
        status("Installing new components (this can take a minute)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                        str(APP_DIR / "requirements.txt")], check=False)
        return True
    return False


def restart() -> None:
    """Start a fresh copy of the app and exit this one."""
    args = [sys.executable, str(APP_DIR / "main.py")]
    if sys.platform.startswith("win"):
        subprocess.Popen(args, cwd=str(APP_DIR), creationflags=0x00000008)  # DETACHED_PROCESS
    else:
        subprocess.Popen(args, cwd=str(APP_DIR), start_new_session=True)
    os._exit(0)
