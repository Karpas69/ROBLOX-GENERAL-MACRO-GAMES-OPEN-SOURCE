@echo off
title Kokushibo Macro
cd /d "%~dp0"
python "%~dp0kokushibo_macro.py" %*
if %errorlevel%==9009 (
    py -3 "%~dp0kokushibo_macro.py" %*
)
echo.
pause
