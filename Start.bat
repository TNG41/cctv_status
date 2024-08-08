@echo off
cd /d %~dp0

echo Running Web Server
python web.py

echo Running Camera Checking
python camera_check.py

pause
