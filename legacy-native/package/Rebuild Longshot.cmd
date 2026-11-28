@echo off
rem Hyrule HUD Suite - Rebuild Longshot: builds your Longshot game again with its installed mods (no command line needed).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0hhs\rebuild.ps1" %*
echo.
pause
