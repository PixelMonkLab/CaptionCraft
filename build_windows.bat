@echo off
REM ==== Build a standalone CaptionCraft.exe (no Python needed on the target PC) ====
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
".venv\Scripts\pyinstaller.exe" --noconfirm --clean CaptionCraft.spec
echo.
echo Done. Your app is in:  dist\CaptionCraft\CaptionCraft.exe
echo Zip the whole dist\CaptionCraft folder to share it.
pause
