@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.11-64 -m venv .venv
  if errorlevel 1 (
    echo Could not create an environment. Install 64-bit Python 3.11 and its Python Launcher, then retry.
    pause
    exit /b 1
  )
)
if not exist ".venv\installed.ok" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Dependency installation failed. Check the error above and your internet connection, then retry.
    pause
    exit /b 1
  )
  echo installed>".venv\installed.ok"
)
echo Starting Nimva. Keep this window open; right-click the tray icon and choose Quit to exit.
".venv\Scripts\python.exe" app.py
if errorlevel 1 (
  echo The application stopped with an error. See the output above.
  pause
  exit /b 1
)
endlocal
