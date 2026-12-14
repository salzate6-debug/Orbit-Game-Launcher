@echo off
setlocal
cd /d "%~dp0"
set "EXE=%~dp0dist\OrbitLauncher.exe"
if not exist "%EXE%" set "EXE=%~dp0OrbitLauncher.exe"
if not exist "%EXE%" (echo No se encontro OrbitLauncher.exe. Ejecuta build.bat primero. & pause & exit /b 1)
start "" /wait "%EXE%" --desktop-shortcut
exit /b %errorlevel%
