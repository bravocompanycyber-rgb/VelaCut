@echo off
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto setup
%PY% -c "import PyQt5.QtWidgets, PyQt5.QtMultimediaWidgets" >nul 2>nul
if errorlevel 1 goto setup
where pyw >nul 2>nul && (start "" pyw -3 run.py %* & exit /b 0)
where pythonw >nul 2>nul && (start "" pythonw run.py %* & exit /b 0)
%PY% run.py %*
exit /b 0

:setup
call "%~dp0setup_windows.bat"
exit /b 0
