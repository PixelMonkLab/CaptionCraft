# PyInstaller spec - builds a real native app (no Python needed):
#   macOS  -> dist/CaptionCraft.app
#   Windows-> dist/CaptionCraft/CaptionCraft.exe
#   Linux  -> dist/CaptionCraft/CaptionCraft
# Build with:  pyinstaller --noconfirm --clean CaptionCraft.spec
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

datas, binaries, hidden = [], [], []

# packages whose data files / native libraries must be bundled
for pkg in ("faster_whisper", "ctranslate2", "imageio_ffmpeg", "tokenizers", "av"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
# onnxruntime (voice activity detection): only the runtime, not its optional tooling
binaries += collect_dynamic_libs("onnxruntime")
datas += collect_data_files("onnxruntime", includes=["capi/*"])
hidden += ["onnxruntime", "onnxruntime.capi._pybind_state", "huggingface_hub", "certifi"]
datas += collect_data_files("certifi")
datas += [("assets", "assets")]

icon = None
if sys.platform.startswith("win"):
    icon = "assets/icon.ico"
elif sys.platform == "darwin":
    icon = "assets/icon.icns"

EXCLUDES = [
    # not used - keeps the app small and avoids broken runtime hooks
    "tkinter", "matplotlib", "IPython", "jupyter", "notebook", "pandas", "scipy", "sympy",
    "torch", "torchaudio", "tensorflow", "keras", "transformers", "onnxruntime.transformers",
    "onnxruntime.quantization", "onnxruntime.tools", "pkg_resources", "setuptools", "distutils",
    "pytest", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtDesigner", "PySide6.QtBluetooth",
]

a = Analysis(["main.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=EXCLUDES, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CaptionCraft", console=False, icon=icon,
          argv_emulation=False, codesign_identity=None, entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="CaptionCraft")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="CaptionCraft.app", icon=icon, bundle_identifier="app.captioncraft",
                 info_plist={
                     "CFBundleName": "CaptionCraft",
                     "CFBundleDisplayName": "CaptionCraft",
                     "CFBundleShortVersionString": "1.0.0",
                     "NSHighResolutionCapable": True,
                     "LSMinimumSystemVersion": "11.0",
                     "NSRequiresAquaSystemAppearance": False,
                     "CFBundleDocumentTypes": [{
                         "CFBundleTypeName": "Video",
                         "CFBundleTypeRole": "Viewer",
                         "LSItemContentTypes": ["public.movie", "public.audio"],
                     }],
                 })
