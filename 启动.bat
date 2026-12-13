@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting Xiangqi Observer...
python app.py %1
pause
