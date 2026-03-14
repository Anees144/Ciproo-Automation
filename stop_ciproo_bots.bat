@echo off
setlocal enableextensions

for %%P in (8501 8502) do (
  for /f "tokens=5" %%A in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do (
    echo Stopping PID %%A on port %%P ...
    taskkill /PID %%A /F >nul 2>nul
  )
)

echo Stop command completed.
endlocal
