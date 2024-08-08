@echo off
cd /d %~dp0
python web.py
python camera_check.py
pause
