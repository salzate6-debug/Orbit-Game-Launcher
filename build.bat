@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "EXE=%CD%\dist\OrbitLauncher.exe"
set "SETUP=%CD%\installer_output\OrbitLauncher_Setup.exe"
set "REUSE="
set "SHORTCUT="
:args
if "%~1"=="" goto ready
if /i "%~1"=="--solo-instalador" (set "REUSE=1") else if /i "%~1"=="--con-acceso" (set "SHORTCUT=1") else if /i not "%~1"=="--sin-acceso" (
    echo Uso: build.bat [--solo-instalador] [--con-acceso ^| --sin-acceso]
    exit /b 2
)
shift
goto args

:ready
if defined REUSE goto payload
python -c "import sys,struct; sys.exit(0 if sys.version_info >= (3,11) and struct.calcsize('P')==8 else 1)" || (echo Se necesita Python 3.11 o superior de 64 bits. & exit /b 1)
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 exit /b 1
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt || exit /b 1
"%PY%" branding.py || exit /b 1
"%PY%" -m PyInstaller --clean --noconfirm OrbitLauncher.spec || (echo No se pudo compilar. Cierra Orbit si esta abierto. & exit /b 1)
"%PY%" verify_build.py "%EXE%" || (echo Fallo la verificacion del ejecutable. & exit /b 1)

:payload
if not exist "%EXE%" (
    echo Falta dist\OrbitLauncher.exe. Ejecuta build.bat sin --solo-instalador.
    exit /b 1
)
echo Ejecutable listo: "%EXE%"
rem El instalador gestiona los accesos. El enlace de desarrollo es opcional.
if defined SHORTCUT start "" /wait "%EXE%" --desktop-shortcut

rem ISCC permite indicar una copia portatil con su ruta absoluta.
if defined ISCC if exist "%ISCC%" goto compile
set "ISCC="
for %%I in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%ProgramW6432%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
    if not defined ISCC if exist "%%~fI" set "ISCC=%%~fI"
)
if not defined ISCC for %%I in (ISCC.exe) do set "ISCC=%%~$PATH:I"
if defined ISCC goto compile
echo AVISO: No se encontro ISCC.exe. El ejecutable anterior sigue disponible.
echo No se genero un nuevo instalador. Descarga Inno Setup 6 desde:
echo https://jrsoftware.org/isdl.php
echo Despues ejecuta build.bat --solo-instalador
exit /b 0

:compile
echo Compilando el instalador con "%ISCC%"...
"%ISCC%" /Qp "%CD%\installer.iss"
if errorlevel 1 (
    echo Fallo Inno Setup. Se conserva el ejecutable de dist.
    exit /b 1
)
if not exist "%SETUP%" (echo No se encontro el instalador de salida. & exit /b 1)
echo Instalador listo: "%SETUP%"
exit /b 0
