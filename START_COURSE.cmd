@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\package\native\bin\pg_ctl.exe" goto external
set DATABASE_URL=postgresql+psycopg2://postgres@127.0.0.1:55439/mispris_course_demo
set PGCTL=.venv\package\native\bin\pg_ctl.exe
"%PGCTL%" -D .venv\pgdata status >nul 2>nul
if not errorlevel 1 goto run
"%PGCTL%" -D .venv\pgdata -o "-p 55439 -h 127.0.0.1" -l pg.log start || goto fail
set OWN_DB=yes
goto run
:external
if not exist .venv\Scripts\python.exe py -m venv .venv || goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
:run
.venv\Scripts\python.exe scripts\run_course.py
set RESULT=%ERRORLEVEL%
if defined OWN_DB "%PGCTL%" -D .venv\pgdata stop -m fast
if "%RESULT%"=="0" exit /b 0
:fail
pause
exit /b 1
