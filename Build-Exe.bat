@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\installed.ok" (echo Run Start.bat first to install dependencies. & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 (echo PyInstaller installation failed. & pause & exit /b 1)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --onedir --name Nimva --icon nimva.ico --add-data "nimva.ico;." --add-data "assets\companions.png;assets" --add-data "assets\other_companions.png;assets" --collect-all sherpa_onnx --collect-all _sounddevice_data --collect-all pynput app.py
if errorlevel 1 (echo Build failed. & pause & exit /b 1)
echo Built dist\Nimva\Nimva.exe. Keep the dist folder contents together.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Create-Desktop-Shortcut.ps1"
if errorlevel 1 echo Desktop shortcut failed; run Create-Desktop-Shortcut.bat after the build.
pause
endlocal
