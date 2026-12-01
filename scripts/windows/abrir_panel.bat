@echo off
rem Abre el panel local en el navegador.
cd /d "%~dp0..\.."
title Panel de informes
".venv\Scripts\python.exe" src\panel.py
pause
