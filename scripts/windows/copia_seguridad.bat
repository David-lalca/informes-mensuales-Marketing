@echo off
rem Copia de seguridad cifrada. La lanza la tarea programada diaria.
cd /d "%~dp0..\.."
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" src\copia_seguridad.py >> logs\copia_seguridad.log 2>&1
echo Codigo de salida: %errorlevel% >> logs\copia_seguridad.log
exit /b %errorlevel%
