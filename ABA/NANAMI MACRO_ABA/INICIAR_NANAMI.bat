@echo off
title Nanami Macro
cd /d "%~dp0"
python "%~dp0nanami_macro.py" %*
if %errorlevel%==9009 (
    py -3 "%~dp0nanami_macro.py" %*
)
echo.
pause
