@echo off
setlocal
cd /d "%~dp0"
if exist ".env" for /f "usebackq tokens=1,* delims==" %%A in (".env") do if not "%%A"=="" set "%%A=%%B"
where pythonw >nul 2>nul && (start "" pythonw -X utf8 -m skydive.desktop_ui) || (start "" python -X utf8 -m skydive.desktop_ui)
