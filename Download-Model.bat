@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Download-Model.ps1"
if errorlevel 1 echo Model setup failed. See the error above.
pause
