@echo off
title Study AI
cd /d "%~dp0backend"

if exist venv\Scripts\activate.bat goto haveenv
echo Setting things up for the first time. This can take a few minutes...
python -m venv venv
if errorlevel 1 goto nopython

:haveenv
call venv\Scripts\activate.bat
pip install -q -r requirements.txt
if errorlevel 1 goto pipfail

if exist .env goto haveenvfile
echo.
set /p KEY=Paste your Groq API key here and press Enter: 
>.env echo GROQ_API_KEY=%KEY%

:haveenvfile
echo.
echo Starting Study AI. Your browser will open in a few seconds.
echo Keep this window open while you use the app. Close it to stop.
start "" cmd /c "timeout /t 5 >nul & start http://localhost:8000"
python -m uvicorn main:app --port 8000
pause
exit /b

:nopython
echo.
echo Python was not found. Install it from https://www.python.org/downloads/
echo and tick "Add Python to PATH" in the installer. Then double-click start.bat again.
pause
exit /b

:pipfail
echo.
echo Installing the requirements failed. Check your internet connection and try again.
pause
