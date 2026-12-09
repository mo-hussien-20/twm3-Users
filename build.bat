@echo off
setlocal
cd /d "%~dp0"
title Building Twm3 - Users

rem Usage:  build.bat          -> final exe (no console window)
rem         build.bat debug    -> exe WITH a console window, to see errors

for %%F in (app.py engine.py tools.py data.json) do (
    if not exist "%%F" (
        echo [ERROR] Missing file: %%F
        pause
        exit /b 1
    )
)

set MODE=--noconsole
if /i "%~1"=="debug" set MODE=--console

set ICONARGS=
if exist icon.ico (
    set ICONARGS=--icon icon.ico --add-data "icon.ico;."
) else (
    echo [WARNING] icon.ico not found - building without a custom icon.
)

set ICONSARGS=
if exist icons set ICONSARGS=--add-data "icons;icons"

echo.
echo === Installing requirements ===
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] pip failed. Check your internet connection.
    pause
    exit /b 1
)

echo.
echo === Building ===
python -m PyInstaller --noconfirm --clean --onefile %MODE% --name Twm3-Users ^
    %ICONARGS% %ICONSARGS% ^
    --add-data "data.json;." ^
    --collect-all customtkinter ^
    --hidden-import socks --hidden-import urllib3.contrib.socks ^
    app.py
if errorlevel 1 (
    echo [ERROR] Build failed. See the messages above.
    pause
    exit /b 1
)

echo.
echo === Done ===
echo Your file:  %~dp0dist\Twm3-Users.exe
pause
