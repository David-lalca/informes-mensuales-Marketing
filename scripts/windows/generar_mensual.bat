@echo off
rem Genera los informes del mes anterior de los clientes activos. La lanza la tarea programada.
cd /d "%~dp0..\.."
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
echo ===== %date% %time% ===== >> logs\generacion_mensual.log
".venv\Scripts\python.exe" src\main.py --mes anterior >> logs\generacion_mensual.log 2>&1
echo Codigo de salida: %errorlevel% >> logs\generacion_mensual.log
exit /b %errorlevel%
