@echo off
rem Starts the live subtitle translator without a console window.
set "VENV=%USERPROFILE%\SubTrans\venv"
if not exist "%VENV%\Scripts\pythonw.exe" call "%~dp0setup.bat"
cd /d "%~dp0"
start "" "%VENV%\Scripts\pythonw.exe" -m subtrans
