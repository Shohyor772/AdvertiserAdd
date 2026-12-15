@echo off
cd /d "%~dp0"
setlocal
set PYTHONUTF8=1
venv\Scripts\python.exe manage.py test catalog.test_unit -v 2
set "result=%errorlevel%"
pause
exit /b %result%
