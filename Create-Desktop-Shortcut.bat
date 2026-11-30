@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Create-Desktop-Shortcut.ps1"
if errorlevel 1 echo Could not create shortcut. Check the message above.
pause
