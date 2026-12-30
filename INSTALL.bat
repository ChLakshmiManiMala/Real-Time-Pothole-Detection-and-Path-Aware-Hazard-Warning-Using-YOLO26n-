@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
title Pothole Detector -- Auto Setup Installer
color 0A

:: ============================================================
:: AUTO-ELEVATE: Re-launch as Administrator if not already
:: ============================================================
net session >nul 2>&1
if %errorLevel% NEQ 0 (
    echo Requesting Admin privileges - please accept the UAC prompt.

    powershell -NoProfile -Command "Start-Process cmd.exe -ArgumentList '/k """%~f0"""' -Verb RunAs"


    exit /b
)

:: Now running as Admin
cd /d "%~dp0"

echo.
echo ============================================================
echo   POTHOLE DETECTOR -- AUTO SETUP
echo   Python 3.11 + All Packages + FFmpeg
echo   Just wait -- everything installs automatically
echo ============================================================
echo.
echo [OK] Running as Administrator
echo.

:: ============================================================
:: STEP 1: Check winget
:: ============================================================
winget --version >nul 2>&1
if %errorLevel% NEQ 0 (
    echo [WARN] winget not found -- will use direct download instead.
    set NO_WINGET=1
) else (
    echo [OK] winget is available
    set NO_WINGET=0
)
echo.

:: ============================================================
:: STEP 2: Check / Install Python 3.11
:: ============================================================
echo [STEP 1 of 4] Checking Python.

set PYTHON_EXE=

:: Check common locations first
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
    set PYTHON_EXE=%LocalAppData%\Programs\Python\Python311\python.exe
    goto :python_found
)
if exist "C:\Python311\python.exe" (
    set PYTHON_EXE=C:\Python311\python.exe
    goto :python_found
)
if exist "%ProgramFiles%\Python311\python.exe" (
    set PYTHON_EXE=%ProgramFiles%\Python311\python.exe
    goto :python_found
)

:: Try PATH
where python >nul 2>&1
if %errorLevel% EQU 0 (
    REM Check it's actually 3.x
    for /f "tokens=2" %%v in ('python --version 2^>^&1') do (
        set PYVER=%%v
        set PYTHON_EXE=python
    )
    goto :python_found
)

:: Python not found -- install it
echo [*] Python not found. Installing Python 3.11.

if "!NO_WINGET!"=="0" (
    winget install --id Python.Python.3.11 --source winget --accept-package-agreements --accept-source-agreements --silent
    if !errorLevel! EQU 0 (
        echo [OK] Python 3.11 installed via winget.
        REM Refresh path
        if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
            set PYTHON_EXE=%LocalAppData%\Programs\Python\Python311\python.exe
        ) else (
            set PYTHON_EXE=python
        )
        goto :python_found
    )
)

:: Fallback: download Python installer via PowerShell
echo [*] Downloading Python 3.11.9 installer directly.
set PY_INSTALLER=%TEMP%\python-3.11.9-amd64.exe
powershell -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile '!PY_INSTALLER!' -UseBasicParsing"
if not exist "!PY_INSTALLER!" (
    echo [ERROR] Could not download Python. Check your internet connection.
    pause
    exit /b 1
)
"!PY_INSTALLER!" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_tcltk=0 Include_test=0
del "!PY_INSTALLER!" >nul 2>&1
set PYTHON_EXE=%LocalAppData%\Programs\Python\Python311\python.exe
if not exist "!PYTHON_EXE!" set PYTHON_EXE=python
echo [OK] Python 3.11.9 installed.

:python_found
"!PYTHON_EXE!" --version 2>nul
if %errorLevel% NEQ 0 (
    echo [ERROR] Python still not found after install.
    echo         Download manually: https://www.python.org/downloads/release/python-3119/
    echo         Tick "Add python.exe to PATH" during install, then rerun this bat.
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('"!PYTHON_EXE!" --version 2^>^&1') do echo [OK] Python: %%v
echo.

:: ============================================================
:: STEP 3: Upgrade pip
:: ============================================================
echo [STEP 2 of 4] Upgrading pip.
"!PYTHON_EXE!" -m pip install --upgrade pip --quiet
echo [OK] pip upgraded
echo.

:: ============================================================
:: STEP 4: Install Python packages
:: ============================================================
echo [STEP 3 of 4] Installing Python packages (5-15 min first time).

if not exist "%~dp0requirements.txt" (
    echo [ERROR] requirements.txt not found in project folder.
    pause
    exit /b 1
)

echo [*] Installing PyTorch CPU (works on all PCs including without NVIDIA GPU).
"!PYTHON_EXE!" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu --quiet
if %errorLevel% NEQ 0 (
    echo [WARN] Official URL failed. Trying standard pip.
    "!PYTHON_EXE!" -m pip install torch torchvision --quiet
)
echo [OK] PyTorch installed

echo [*] Installing Flask, OpenCV, YOLO, NumPy and others.
"!PYTHON_EXE!" -m pip install "flask>=2.3.0" "opencv-python>=4.8.0" "pyyaml>=6.0" "numpy>=1.24.0" "shapely>=2.0.0" "huggingface_hub>=0.20.0" "requests>=2.28.0" "ultralytics>=8.4.0" "pytest>=7.4.0" --quiet
if %errorLevel% NEQ 0 (
    echo [WARN] Retrying from requirements.txt.
    "!PYTHON_EXE!" -m pip install -r "%~dp0requirements.txt" --quiet
)
echo [OK] All Python packages done
echo.

:: ============================================================
:: STEP 5: Install FFmpeg
:: ============================================================
echo [STEP 4 of 4] Installing FFmpeg (needed for beep sound in output videos).

ffmpeg -version >nul 2>&1
if %errorLevel% EQU 0 (
    echo [OK] FFmpeg already installed
    goto :ffmpeg_done
)

if "!NO_WINGET!"=="1" goto :try_ffmpeg_download

echo [*] Installing FFmpeg via winget...
winget install --id Gyan.FFmpeg --source winget --accept-package-agreements --accept-source-agreements --silent
if %errorLevel% EQU 0 (
    echo [OK] FFmpeg installed
    goto :ffmpeg_done
)

:try_ffmpeg_download
echo [*] Downloading FFmpeg essentials directly...
set FFZIP=%TEMP%\ffmpeg-essentials.zip
set FFDIR=C:\ffmpeg
powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile '%TEMP%\ffmpeg-essentials.zip' -UseBasicParsing" 2>nul
if not exist "%FFZIP%" goto :ffmpeg_manual

powershell -NoProfile -Command "Expand-Archive -Path '%TEMP%\ffmpeg-essentials.zip' -DestinationPath '%TEMP%\ffmpeg_tmp' -Force" 2>nul
powershell -NoProfile -Command "Get-ChildItem -Path '%TEMP%\ffmpeg_tmp\ffmpeg-*\bin' | Copy-Item -Destination 'C:\ffmpeg\bin' -Recurse -Force" 2>nul
del "%FFZIP%" >nul 2>&1
rd /s /q "%TEMP%\ffmpeg_tmp" >nul 2>&1

if exist "C:\ffmpeg\bin\ffmpeg.exe" (
    powershell -NoProfile -Command "[System.Environment]::SetEnvironmentVariable('PATH', [System.Environment]::GetEnvironmentVariable('PATH','Machine') + ';C:\ffmpeg\bin', 'Machine')" 2>nul
    set "PATH=!PATH!;C:\ffmpeg\bin"
    echo [OK] FFmpeg installed to C:\ffmpeg\bin and added to PATH
    goto :ffmpeg_done
)

:ffmpeg_manual
echo [INFO] FFmpeg could not be installed automatically.
echo        App still works fine -- just no beep sound in downloaded videos.
echo        Manual: download from https://www.gyan.dev/ffmpeg/builds/
echo        Extract and add the bin folder to your system PATH.

:ffmpeg_done
echo.

:: ============================================================
:: STEP 6: Setup project files
:: ============================================================
echo [*] Setting up project.

:: Create .env
if not exist "%~dp0.env" (
    if exist "%~dp0.env.example" (
        copy "%~dp0.env.example" "%~dp0.env" >nul
        echo [OK] .env config created
    )
) else (
    echo [OK] .env already exists
)

:: Create folders
if not exist "%~dp0uploads" mkdir "%~dp0uploads"
if not exist "%~dp0outputs" mkdir "%~dp0outputs"
if not exist "%~dp0models"  mkdir "%~dp0models"
echo [OK] Folders created: uploads, outputs, models
echo.

:: ============================================================
:: STEP 7: Verify everything
:: ============================================================
echo [*] Verifying installation.
"!PYTHON_EXE!" -c "import flask, cv2, numpy, yaml, ultralytics; print('[OK] All core packages working correctly')"
if %errorLevel% NEQ 0 (
    echo [WARN] Some packages may have issues. Run:
    echo        python -m pip install -r requirements.txt
)
echo.

:: ============================================================
:: CREATE START_APP.bat
:: ============================================================
set STARTBAT=%~dp0START_APP.bat
echo @echo off > "!STARTBAT!"
echo chcp 65001 ^>nul >> "!STARTBAT!"
echo title Pothole Detector >> "!STARTBAT!"
echo color 0A >> "!STARTBAT!"
echo echo. >> "!STARTBAT!"
echo echo  ========================================== >> "!STARTBAT!"
echo echo    POTHOLE DETECTOR - Starting. >> "!STARTBAT!"
echo echo    Open browser at: http://127.0.0.1:5000 >> "!STARTBAT!"
echo echo  ========================================== >> "!STARTBAT!"
echo echo. >> "!STARTBAT!"
echo cd /d "%~dp0" >> "!STARTBAT!"
echo "!PYTHON_EXE!" app.py >> "!STARTBAT!"
echo pause >> "!STARTBAT!"

echo [OK] START_APP.bat created
echo.

:: ============================================================
:: FINAL SUMMARY
:: ============================================================
echo.
echo ============================================================
echo   ALL DONE! Setup complete.
echo ============================================================
echo.
echo   IMPORTANT: Put your model file here:
echo   %~dp0models\pothole_yolo26n.pt
echo.
echo   TO RUN THE APP:
echo   Double-click  START_APP.bat
echo   Then open:    http://127.0.0.1:5000
echo.
echo ============================================================
echo.
echo Press any key to close this window.
pause >nul
endlocal
