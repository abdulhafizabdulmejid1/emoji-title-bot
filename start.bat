@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".env" (
  echo [!] .env file not found. Copying .env.example to .env ...
  copy ".env.example" ".env" >nul
  echo [!] Open .env and paste your BOT_TOKEN from @BotFather, then run start.bat again.
  pause
  exit /b 1
)

where python >nul 2>nul
if %errorlevel%==0 (
  python run.py
) else (
  "%LocalAppData%\Programs\Python\Python311\python.exe" run.py
)
pause
