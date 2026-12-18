@echo off
title ASTD AFK Helper
cd /d "%~dp0"
python "%~dp0AUTOPLAYCLIC.PY" %*
if %errorlevel%==9009 (
    py -3 "%~dp0AUTOPLAYCLIC.PY" %*
)
echo.
pause
