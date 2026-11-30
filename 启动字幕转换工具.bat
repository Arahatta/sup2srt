@echo off
if not exist "%~dp0venv\Scripts\pythonw.exe" (
  echo [!] venv not found. Create it first:
  echo     python -m venv venv
  echo     venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)
start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0gui.py"
