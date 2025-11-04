@echo off
setlocal enabledelayedexpansion

echo ========================================
echo QPG Complete Distribution Builder
echo Created by Arvind Menon
echo ========================================
echo.

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH
    echo Please install Python 3.8+ and try again
    pause
    exit /b 1
)

echo [INFO] Python version:
python --version
echo.

REM Check if virtual environment exists
if not exist "venv" (
    echo [INFO] Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment
        pause
        exit /b 1
    )
)

REM Activate virtual environment
echo [INFO] Activating virtual environment...
call venv\Scripts\activate.bat
if errorlevel 1 (
    echo [ERROR] Failed to activate virtual environment
    pause
    exit /b 1
)

REM Upgrade pip
echo [INFO] Upgrading pip...
python -m pip install --upgrade pip

REM Install requirements
echo [INFO] Installing requirements...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install requirements
    pause
    exit /b 1
)

REM Install PyInstaller if not present
echo [INFO] Checking PyInstaller...
pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing PyInstaller...
    pip install pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install PyInstaller
        pause
        exit /b 1
    )
)

REM Clean previous builds
echo [INFO] Cleaning previous builds...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "__pycache__" rmdir /s /q "__pycache__"
if exist "QPG_Installer.exe" del "QPG_Installer.exe"

REM Build the application
echo [INFO] Building application with optimized spec...
pyinstaller --clean app_simple_optimized.spec

if errorlevel 1 (
    echo [ERROR] Build failed!
    echo Check the error messages above
    pause
    exit /b 1
)

echo.
echo [SUCCESS] Application built successfully!
echo.

REM Check if NSIS is available for installer creation
where makensis >nul 2>&1
if errorlevel 1 (
    echo [WARNING] NSIS not found in PATH
    echo [INFO] You can download NSIS from: https://nsis.sourceforge.io/
    echo [INFO] After installing NSIS, add it to your PATH to create installers
    echo.
    echo [INFO] For now, you can distribute the folder: dist\QPG\
    echo [INFO] Users can run QPG.exe directly from that folder
    echo.
    goto :test_app
) else (
    echo [INFO] Creating installer with NSIS...
    makensis installer.nsi
    if errorlevel 1 (
        echo [WARNING] Installer creation failed
        echo [INFO] You can still distribute the folder: dist\QPG\
    ) else (
        echo [SUCCESS] Installer created: QPG_Installer.exe
    )
)

:test_app
echo.
echo [INFO] Testing the executable...
echo.

REM Test the executable
cd dist\QPG
echo [INFO] Current directory: %cd%
echo [INFO] Files in directory:
dir

echo.
echo [INFO] Testing executable startup (browser mode)...
timeout /t 2 /nobreak >nul
start /wait QPG.exe --browser

echo.
echo ========================================
echo [SUCCESS] Distribution creation completed!
echo ========================================
echo.

if exist "..\..\QPG_Installer.exe" (
    echo [INSTALLER] QPG_Installer.exe - Professional installer for end users
    echo [PORTABLE]  dist\QPG\ folder - Portable version (no installation required)
) else (
    echo [PORTABLE]  dist\QPG\ folder - Portable version (no installation required)
    echo [NOTE]      Install NSIS to create professional installer
)

echo.
echo [DISTRIBUTION GUIDE]
echo 1. For end users: Share QPG_Installer.exe (if available)
echo 2. For portable use: Share the entire dist\QPG\ folder
echo 3. Requirements: Windows 10/11, no additional software needed
echo.
echo [USAGE]
echo - Desktop mode: Run QPG.exe
echo - Browser mode: Run QPG.exe --browser
echo.

cd ..\..
pause