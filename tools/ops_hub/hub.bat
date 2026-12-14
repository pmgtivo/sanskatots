@echo off
rem Ops Hub for Windows. Usage: hub.bat setup, hub.bat check, hub.bat tests, hub.bat labels FOLDER, hub.bat daily FOLDER
setlocal
set "PYCMD=python"
where py >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
%PYCMD% "%~dp0hub.py" %*
exit /b %ERRORLEVEL%
