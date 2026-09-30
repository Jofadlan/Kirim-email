@echo off
chcp 65001 >nul
title Kirim Email Otomatis
cd /d "%~dp0"
python send_email.py
echo.
pause
