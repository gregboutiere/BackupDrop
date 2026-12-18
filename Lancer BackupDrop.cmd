@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Environnement manquant. Voir README.md pour l'installation.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "%~dp0app.py" %*
if errorlevel 1 pause
