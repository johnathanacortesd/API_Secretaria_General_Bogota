@echo off
rem Doble clic: muestra el menu. Desde el Programador de tareas: boletin.bat 1pm
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
  echo Primera vez: instalando lo necesario. Puede tardar varios minutos.
  py -3.13 -m venv .venv || py -3.12 -m venv .venv || goto sin_python
)
if not exist ".venv\instalado.txt" (
  "%PY%" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 goto sin_paquetes
  echo ok> ".venv\instalado.txt"
)

if not "%~1"=="" (
  "%PY%" boletin_automatico.py %*
  exit /b
)

echo.
echo   BOLETIN SECRETARIA GENERAL
echo   1. Procesar boletin de la 1 p.m.
echo   2. Procesar boletin de las 6 p.m.
echo   3. Actualizar Power BI y resumen de la 1 p.m.
echo   4. Actualizar Power BI y resumen de las 6 p.m.
echo.
choice /c 1234 /n /m "Elige una opcion (1-4): "
if errorlevel 4 goto act6
if errorlevel 3 goto act1
if errorlevel 2 goto proc6
"%PY%" boletin_automatico.py 1pm
goto fin
:proc6
"%PY%" boletin_automatico.py 6pm
goto fin
:act1
"%PY%" boletin_automatico.py 1pm --actualizar
goto fin
:act6
"%PY%" boletin_automatico.py 6pm --actualizar
goto fin

:sin_python
echo No se encontro Python 3.13. Instalalo desde python.org y vuelve a intentar.
echo Las versiones mas nuevas, como la 3.14, no sirven con los paquetes de la app.
goto fin
:sin_paquetes
echo No se pudieron instalar los paquetes. Revisa la conexion y vuelve a intentar.
:fin
echo.
pause
