@echo off
rem Builds a standalone VelaCut.exe (no Python needed on the target PC).
rem For Windows 8 support build with Python 3.8 + PyQt5 5.15.
cd /d "%~dp0"
set "PY=py -3"
where py >nul 2>nul || set "PY=python"
%PY% -m pip install --user -r requirements.txt pyinstaller
%PY% -m PyInstaller --noconfirm --clean --windowed --name VelaCut --icon assets\logo.ico ^
  --add-data "assets;assets" --add-data "docs;docs" run.py
if errorlevel 1 (echo Build failed & pause & exit /b 1)
copy /y README.md dist\VelaCut\ >nul
echo.
echo  Done: dist\VelaCut\VelaCut.exe  (FFmpeg downloads automatically on first start)
pause
