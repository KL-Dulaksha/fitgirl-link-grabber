@echo off
setlocal
cd /d "%~dp0\.."
python -m PyInstaller --noconfirm --clean --onefile --windowed --name FitGirlLinkGrabber --icon "assets\icons\fitgirl-icon.ico" --add-data "assets;assets" --paths src --collect-all customtkinter --collect-all nodriver --distpath . src\app.py
if errorlevel 1 (
    echo Build failed.
    exit /b 1
)
echo Build succeeded: FitGirlLinkGrabber.exe
