@echo off
chcp 65001 >nul
cd /d %~dp0
rem Diagnostico de CreatorTube: revisa tu PC y crea reporte-diagnostico.txt
rem para enviarselo a Milo. No gasta dinero ni cambia tus proyectos.
rem Consejo: abre OmniTube primero para detectar tus modelos FLUX/Wan.
echo CreatorTube - Diagnostico
echo Deja OmniTube abierto si puedes, para detectar tu FLUX/Wan.
echo.
where py >nul 2>nul
if not errorlevel 1 (
  py -3 diagnostico.py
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
python diagnostico.py
pause
