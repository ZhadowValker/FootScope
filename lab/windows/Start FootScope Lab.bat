@echo off
title FootScope Lab - keep this window open
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo FootScope Lab is not installed yet. Double-click "Install FootScope Lab.bat" first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m footscope_lab.cli serve
if errorlevel 1 pause
