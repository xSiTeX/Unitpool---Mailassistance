@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Unitpool Vorfuehrung (frisch)
echo Legt alle Beispieldaten neu an (passend zum heutigen Tag) und startet die Vorfuehr-Version.
python -m unitpool_mail demo --neu
pause
