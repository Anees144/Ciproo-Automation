@echo off
setlocal

echo Building CIPROO executables...

python -m pip install pyinstaller

if not exist dist mkdir dist
if not exist build mkdir build

python -m PyInstaller --noconfirm --clean Ciproo_Admin_Panel.spec
if %ERRORLEVEL% NEQ 0 (
  echo Failed to build Ciproo_Admin_Panel.exe
  exit /b %ERRORLEVEL%
)

echo Ciproo_Admin_Panel.exe built.

python -m PyInstaller --noconfirm --clean Ciproo_User_Bot.spec
if %ERRORLEVEL% NEQ 0 (
  echo Failed to build Ciproo_User_Bot.exe
  exit /b %ERRORLEVEL%
)

echo Ciproo_User_Bot.exe built.

if not exist Ciproo_Enterprise_v11 mkdir Ciproo_Enterprise_v11
copy /Y dist\Ciproo_Admin_Panel.exe Ciproo_Enterprise_v11\ >nul
copy /Y dist\Ciproo_User_Bot.exe Ciproo_Enterprise_v11\ >nul
if exist requirements.txt copy /Y requirements.txt Ciproo_Enterprise_v11\ >nul
if exist logo.ico copy /Y logo.ico Ciproo_Enterprise_v11\ >nul

echo.
echo Distribution ready in folder: Ciproo_Enterprise_v11
echo - Ciproo_User_Bot.exe (User Bot)
echo - Ciproo_Admin_Panel.exe (Admin Panel)
endlocal
pause
