# PyInstaller spec - build with:  pyinstaller CaptionCraft.spec
import sys
from PyInstaller.utils.hooks import collect_all

datas, binaries, hidden = [], [], []
for pkg in ("faster_whisper", "ctranslate2", "imageio_ffmpeg", "av", "onnxruntime", "tokenizers"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
datas += [("assets", "assets")]
icon = "assets/icon.ico" if sys.platform.startswith("win") else ("assets/icon.icns" if sys.platform == "darwin" else None)

a = Analysis(["main.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "IPython"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CaptionCraft", console=False, icon=icon)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="CaptionCraft")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="CaptionCraft.app", icon=icon, bundle_identifier="app.captioncraft")
