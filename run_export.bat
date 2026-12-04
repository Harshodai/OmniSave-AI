@echo off
echo [OmniSave AI] Starting Automated Export...

:: Find Chrome Path
set "CHROME_PATH="
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe"
if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

if not defined CHROME_PATH (
    echo [ERROR] Could not find chrome.exe! 
    echo Please manually launch Chrome with: chrome.exe --remote-debugging-port=9222
    pause
    exit /b
)

:: 1. Check if Chrome debug port is open
netstat -an | find "9222" >nul
if %errorlevel% equ 0 (
    echo [INFO] Chrome is already running on port 9222.
) else (
    echo [INFO] Chrome Found: "%CHROME_PATH%"
    echo [INFO] Launching Debug Browser...
    start "" "%CHROME_PATH%" --remote-debugging-port=9222 --user-data-dir="C:\chrome-debug"
    echo [INFO] Waiting for Chrome to start...
    timeout /t 4 >nul
)

:: 2. Run the Export Script
echo [INFO] Running Export Script...
py tools/full_export_playwright.py

echo.
pause
