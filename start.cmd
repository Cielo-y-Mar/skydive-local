@echo off
setlocal
cd /d "%~dp0"
if exist ".env" for /f "usebackq tokens=1,* delims==" %%A in (".env") do if not "%%A"=="" set "%%A=%%B"
python -X utf8 -m skydive.webapp --open
if errorlevel 1 pause
