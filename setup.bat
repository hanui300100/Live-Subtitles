@echo off
setlocal
rem Creates the Python environment in %USERPROFILE%\SubTrans\venv and installs packages.
set "VENV=%USERPROFILE%\SubTrans\venv"

set "PY="
rem Prefer Python 3.12 (tested), then the newest Python 3, then python on PATH.
where py >nul 2>nul && py -3.12 -c "pass" >nul 2>nul && set "PY=py -3.12"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :nopython

if not exist "%VENV%\Scripts\python.exe" (
    echo [1/2] Creating Python environment: %VENV%
    %PY% -m venv "%VENV%" || goto :err
)
echo [2/2] Installing packages (first time takes a few minutes)...
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip -q
"%VENV%\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt" || goto :err
echo.
echo Setup complete. Double-click run.bat to start.
pause
exit /b 0

:nopython
echo Python 3.11 or newer is required (3.12 recommended): https://www.python.org/downloads/
echo (Check "Add python.exe to PATH" during installation.)
pause
exit /b 1

:err
echo.
echo Setup failed. See the messages above.
pause
exit /b 1
