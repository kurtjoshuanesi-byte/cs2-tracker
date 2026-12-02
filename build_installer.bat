@echo off
REM ============================================
REM CS2 Tracker - Build Installer Script
REM ============================================
REM Usage: build_installer.bat [version]
REM Example: build_installer.bat 1.6.0
REM ============================================

setlocal enabledelayedexpansion

REM Get version from argument or use default
set VERSION=%~1
if "%VERSION%"=="" set VERSION=1.0.0

echo ============================================
echo Building CS2 Tracker Installer v%VERSION%
echo ============================================

REM 1. Clean previous builds
echo [1/4] Cleaning previous builds...
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build
if exist CS2Tracker_Setup_*.exe del /q CS2Tracker_Setup_*.exe

REM 2. Build with PyInstaller (--onedir mode for DLL reliability)
echo [2/4] Building with PyInstaller (--onedir)...
py -m PyInstaller --noconsole --onedir --clean --name "CS2Tracker" --icon="app.ico" --add-data "index.html;." --add-data "app.ico;." desktop_app.py

if errorlevel 1 (
    echo ERROR: PyInstaller build failed!
    exit /b 1
)

REM 3. Verify build output
echo [3/4] Verifying build output...
if not exist "dist\CS2Tracker\CS2Tracker.exe" (
    echo ERROR: CS2Tracker.exe not found in dist\CS2Tracker\
    exit /b 1
)

REM Check for critical DLLs
if not exist "dist\CS2Tracker\python312.dll" (
    echo WARNING: python312.dll not found - checking for python3*.dll
    dir dist\CS2Tracker\python*.dll
)

echo Build verified: dist\CS2Tracker\CS2Tracker.exe exists

REM 4. Update version in .iss file
echo [4/4] Compiling Inno Setup installer...

REM Update version placeholders in .iss file
powershell -Command "(Get-Content CS2Tracker.iss) -replace 'AppVersion=1\.0\.0', 'AppVersion=%VERSION%' -replace 'OutputBaseFilename=CS2Tracker_Setup_v1\.0\.0', 'OutputBaseFilename=CS2Tracker_Setup_v%VERSION%' -replace 'VersionInfoVersion=1\.0\.0', 'VersionInfoVersion=%VERSION%' | Set-Content CS2Tracker.iss"

REM Compile with Inno Setup (iscc.exe)
REM Try common Inno Setup locations
set ISCC_PATH=
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set ISCC_PATH="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set ISCC_PATH="C:\Program Files\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 5\ISCC.exe" set ISCC_PATH="C:\Program Files (x86)\Inno Setup 5\ISCC.exe"
if exist "C:\Program Files\Inno Setup 5\ISCC.exe" set ISCC_PATH="C:\Program Files\Inno Setup 5\ISCC.exe"

if "%ISCC_PATH%"=="" (
    echo ERROR: Inno Setup Compiler (ISCC.exe) not found!
    echo Please install Inno Setup 6 from https://jrsoftware.org/isdl.php
    exit /b 1
)

echo Using Inno Setup: %ISCC_PATH%
%ISCC_PATH% CS2Tracker.iss

if errorlevel 1 (
    echo ERROR: Inno Setup compilation failed!
    exit /b 1
)

REM 5. Verify installer output
echo.
echo ============================================
echo BUILD SUCCESSFUL!
echo ============================================
echo Installer created: CS2Tracker_Setup_v%VERSION%.exe
echo.
echo To test: CS2Tracker_Setup_v%VERSION%.exe
echo.
echo Don't forget to:
echo 1. Upload CS2Tracker_Setup_v%VERSION%.exe to GitHub Releases
echo 2. Tag the release as v%VERSION%
echo 3. Generate SHA256: certutil -hashfile CS2Tracker_Setup_v%VERSION%.exe SHA256

dir CS2Tracker_Setup_v%VERSION%.exe

endlocal