@echo off
cd /d "%~dp0"
venv\Scripts\python.exe scripts\local_postgres.py || exit /b 1
venv\Scripts\python.exe manage.py migrate --noinput || exit /b 1
venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
