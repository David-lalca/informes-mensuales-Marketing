@echo off
rem Abre una ventana para definir la contrasena de las copias de seguridad.
cd /d "%~dp0..\.."
start "" ".venv\Scripts\pythonw.exe" src\configurar_copia.py
