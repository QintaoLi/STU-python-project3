@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Please follow the first-run steps in README.md.
  pause
  exit /b 1
)
"%PY%" start_blog.py
if errorlevel 1 pause
