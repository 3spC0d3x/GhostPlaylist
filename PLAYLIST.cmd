@echo off
cd /d "%~dp0"
title GhostPlaylist
where py >nul 2>nul && (py -3 playlist.py servidor) || (python playlist.py servidor)
if errorlevel 1 pause
