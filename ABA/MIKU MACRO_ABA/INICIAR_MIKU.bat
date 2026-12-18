@echo off
title Miku Macro
cd /d "%~dp0"
python "%~dp0miku_macro.py" %*
if %errorlevel%==9009 (
    py -3 "%~dp0miku_macro.py" %*
)
echo.
pause
