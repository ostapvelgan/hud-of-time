@echo off
rem Hyrule HUD Suite for Longshot: add this mod to Longshot, then press Build in the Longshot Launcher.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0hhs\install.ps1" %*
echo.
pause
