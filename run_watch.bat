@echo off
cd /d "%~dp0"
python watch.py
if errorlevel 1 pause
