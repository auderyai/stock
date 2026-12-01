@echo off
setlocal
set "ROOT=%~dp0..\.."
cd /d "%ROOT%"
if not exist ".venv_krx_menu\Scripts\python.exe" exit /b 2
set "PYTHONUTF8=1"
".venv_krx_menu\Scripts\python.exe" "scripts\run_high_52w_study.py" --mode daily
exit /b %ERRORLEVEL%
