@echo off
setlocal enableextensions

set "BASE=%~dp0"
set "RUNTIME=%USERPROFILE%\Desktop\Ciproo_Runtime"
if not exist "%RUNTIME%" mkdir "%RUNTIME%"
if not exist "%RUNTIME%\sessions" mkdir "%RUNTIME%\sessions"

set "CIPROO_DATA_DIR=%RUNTIME%"
set "CIPROO_SESSION_DIR=%RUNTIME%\sessions"

echo Runtime data: %CIPROO_DATA_DIR%
echo.

echo Starting User Bot on http://127.0.0.1:8501 ...
start "CIPROO USER BOT" cmd /k "cd /d "%BASE%" && set CIPROO_DATA_DIR=%CIPROO_DATA_DIR% && set CIPROO_SESSION_DIR=%CIPROO_SESSION_DIR% && python -m streamlit run ciproo_bot.py --server.headless true --server.address 127.0.0.1 --server.port 8501 --server.fileWatcherType none --browser.gatherUsageStats false"

echo Starting Admin Panel on http://127.0.0.1:8502 ...
start "CIPROO ADMIN PANEL" cmd /k "cd /d "%BASE%" && set CIPROO_DATA_DIR=%CIPROO_DATA_DIR% && set CIPROO_SESSION_DIR=%CIPROO_SESSION_DIR% && python -m streamlit run admin_panel.py --server.headless true --server.address 127.0.0.1 --server.port 8502 --server.fileWatcherType none --browser.gatherUsageStats false"

timeout /t 5 /nobreak >nul
start "" "http://127.0.0.1:8501"
start "" "http://127.0.0.1:8502"

echo.
echo Bots launched. Keep both console windows open while testing.
endlocal
