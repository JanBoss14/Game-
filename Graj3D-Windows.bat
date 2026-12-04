@echo off
rem Uruchamia wersje 3D. Za pierwszym razem instaluje Pythona 3.12 i biblioteki (kilka minut).
chcp 65001 >nul
cd /d "%~dp0"
title Czy na pewno jestem tu sam? 3D

set "PY="
py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY="%LocalAppData%\Programs\Python\Python312\python.exe""

if not defined PY (
    echo Brak Pythona 3.12. Pobieram instalator z python.org...
    powershell -NoProfile -Command "Invoke-WebRequest https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe -OutFile $env:TEMP\python312.exe"
    if errorlevel 1 goto :blad
    echo Instaluje Pythona 3.12 (tylko dla tego uzytkownika)...
    "%TEMP%\python312.exe" /passive InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0
    if errorlevel 1 goto :blad
    set "PY="%LocalAppData%\Programs\Python\Python312\python.exe""
)

if not exist ".venv\.gotowe3d" (
    echo Przygotowuje srodowisko gry...
    %PY% -m venv .venv || goto :blad
    ".venv\Scripts\python" -m pip install --upgrade pip
    ".venv\Scripts\python" -m pip install -r requirements3d.txt || goto :blad
    echo ok> ".venv\.gotowe3d"
)

echo Uruchamiam gre...
".venv\Scripts\python" main3d.py
if errorlevel 1 goto :blad
exit /b 0

:blad
echo.
echo Cos poszlo nie tak. Skopiuj tekst z tego okna i wyslij go Claude.
pause
exit /b 1
