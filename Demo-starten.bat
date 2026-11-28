@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Unitpool Vorfuehrung
where python >nul 2>nul || (
  echo Python fehlt. Bitte von https://www.python.org installieren und dabei "Add Python to PATH" anhaken.
  pause
  exit /b 1
)
echo Startet die Vorfuehr-Version. Fenster offen lassen, solange du sie zeigst. Beenden mit Strg+C.
python -m unitpool_mail demo %*
pause
