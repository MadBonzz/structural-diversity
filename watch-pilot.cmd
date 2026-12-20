@echo off
setlocal
set "PYTHON=%APPDATA%\uv\python\cpython-3.15-windows-x86_64-none\python.exe"
if not exist "%PYTHON%" set "PYTHON=%~dp0.venv-breadth\Scripts\python.exe"
"%PYTHON%" -B -X utf8 "%~dp0scripts\breadth_live.py" %*
