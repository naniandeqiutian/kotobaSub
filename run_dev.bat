@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" -SkipModel
  if errorlevel 1 pause & exit /b 1
)
".venv\Scripts\python.exe" -m app.main
if errorlevel 1 pause
