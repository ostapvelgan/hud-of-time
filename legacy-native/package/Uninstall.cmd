@echo off
rem Hyrule HUD Suite for Longshot: remove this mod from Longshot, then press Build in the Longshot Launcher.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0hhs\install.ps1" -Uninstall %*
echo.
pause
