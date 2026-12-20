@echo off
cd /d "%~dp0"
python main_pyqt6.py
if errorlevel 1 pause
