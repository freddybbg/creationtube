@echo off
chcp 65001 >nul
cd /d %~dp0
rem El lanzador "py" encuentra el Python real aunque Windows tenga
rem el acceso directo de la Microsoft Store ocupando el nombre python.
where py >nul 2>nul
if not errorlevel 1 (
  py -3 app.py serve
  pause
  exit /b
)
where python >nul 2>nul
if errorlevel 1 (
  echo [X] No encontre Python en esta PC.
  echo     Instalalo desde https://www.python.org/downloads/
  echo     IMPORTANTE: marca la casilla "Add Python to PATH" al instalar.
  echo     Despues corre 1-INSTALAR.bat y luego este archivo.
  pause
  exit /b 1
)
python app.py serve
pause
