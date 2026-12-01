@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0REGISTER_WEEKLY_GAINER_STUDY_TASK.ps1"
if errorlevel 1 exit /b 1
pause
