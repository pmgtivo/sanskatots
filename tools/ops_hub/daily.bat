@echo off
rem Daily Orders for Windows. Usage: daily.bat C:\path\to\Labels [--date today or yesterday or YYYY-MM-DD] [--md] [--csv]
call "%~dp0hub.bat" daily %*
exit /b %ERRORLEVEL%
