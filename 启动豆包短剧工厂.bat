@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 豆包短剧工厂控制台: http://127.0.0.1:8901
start "" http://127.0.0.1:8901
python serve.py
pause
