@echo off
setlocal
cd /d "%~dp0"
title VelaCut setup
echo.
echo  ==============  VelaCut - one-time setup  ==============
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
%PY% --version
%PY% -m pip install --upgrade pip --user >nul 2>nul
%PY% run.py --setup
if errorlevel 1 goto failed
echo.
echo  Setup complete. Start VelaCut with VelaCut.bat
echo.
pause
exit /b 0

:nopython
echo  Python was not found.
echo.
echo  Windows 10/11:  winget install -e --id Python.Python.3.12
echo  Windows 8/8.1:  install Python 3.8.10 (the last version that supports Windows 8)
echo                  https://www.python.org/downloads/release/python-3810/
echo                  (tick "Add Python to PATH" in the installer), then run this file again.
echo.
where winget >nul 2>nul && (
  choice /m "Try installing Python with winget now"
  if errorlevel 2 goto end
  winget install -e --id Python.Python.3.12
  echo Close this window, open it again and re-run setup_windows.bat
)
:end
pause
exit /b 1

:failed
echo.
echo  Setup could not finish. Check your internet connection and run it again.
echo  Log: %%APPDATA%%\VelaCut\velacut.log
pause
exit /b 1
