@echo off
rem Label Studio for Windows:  labels.bat C:\path\to\Labels [-o OUT_DIR] [--group product] [options]
call "%~dp0hub.bat" labels %*
exit /b %ERRORLEVEL%
