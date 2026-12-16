@echo off
chcp 65001 >nul
cd /d %~dp0
echo ============================================
echo  CreationTube - Instalacion (1 vez)
echo ============================================
python --version >nul 2>nul
if errorlevel 1 (
  echo [X] No encontre Python. Instalalo desde https://www.python.org/downloads/
  echo     IMPORTANTE: marca la casilla "Add Python to PATH" al instalar.
  echo     Despues vuelve a correr este archivo.
  pause & exit /b 1
)
echo Instalando piezas (imagenes, voz gratis, investigacion y FFmpeg)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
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
