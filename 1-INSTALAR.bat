@echo off
chcp 65001 >nul
cd /d %~dp0
echo ============================================
echo  CreatorTube - Instalacion (1 vez)
echo ============================================
rem El lanzador "py" encuentra el Python real aunque Windows tenga
rem el acceso directo de la Microsoft Store ocupando el nombre python.
set PY=
where py >nul 2>nul
if not errorlevel 1 set PY=py -3
if defined PY goto :have_python
where python >nul 2>nul
if errorlevel 1 (
  echo [X] No encontre Python. Instalalo desde https://www.python.org/downloads/
  echo     IMPORTANTE: marca la casilla "Add Python to PATH" al instalar.
  echo     Despues vuelve a correr este archivo.
  pause & exit /b 1
)
set PY=python
:have_python
%PY% --version
echo Instalando piezas (imagenes, voz gratis, investigacion y FFmpeg)...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo [X] Algo fallo instalando. Mandale una captura de esta ventana a Milo.
  pause & exit /b 1
)
echo.
echo ============================================
echo  Listo. Ahora doble clic en 2-ABRIR.bat
echo ============================================
pause
