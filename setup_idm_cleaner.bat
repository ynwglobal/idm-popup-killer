@echo off
setlocal enabledelayedexpansion
title IDM Cleaner ^& Popup Killer - Setup ^& Launcher
color 0B
cd /d "%~dp0"

:: ── ADMIN CHECK ─────────────────────────────────────────────────────────────
net session >nul 2>&1
if errorlevel 1 (
    echo [*] Requesting administrator privileges...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" 2>nul
    exit /b
)

echo ===============================================================================
echo   [+] IDM CLEANER ^& POPUP KILLER - ENVIRONMENT ^& DEPENDENCY INSTALLER
echo   Working Directory: %CD%
echo ===============================================================================
echo.

:: ── 1. DEEP MULTI-LOCATION PYTHON SEARCH ────────────────────────────────────
echo [*] Searching for a working Python 3.8+ interpreter across the system...
set "PY_CMD="

:: A. Standard commands on PATH
call :TEST_PYTHON "python"
if defined PY_CMD goto :PYTHON_FOUND
call :TEST_PYTHON "py -3"
if defined PY_CMD goto :PYTHON_FOUND
call :TEST_PYTHON "py"
if defined PY_CMD goto :PYTHON_FOUND

:: B. User LocalAppData Programs (Python 3.8 – 3.16)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" (
        call :TEST_PYTHON "%%D\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)

:: C. Program Files (64-bit)
for /d %%D in ("%ProgramFiles%\Python3*") do (
    if exist "%%D\python.exe" (
        call :TEST_PYTHON "%%D\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)

:: D. Program Files (x86)
if defined ProgramFiles(x86) (
    for /d %%D in ("%ProgramFiles(x86)%\Python3*") do (
        if exist "%%D\python.exe" (
            call :TEST_PYTHON "%%D\python.exe"
            if defined PY_CMD goto :PYTHON_FOUND
        )
    )
)

:: E. Root C:\ installs
for /d %%D in ("C:\Python3*") do (
    if exist "%%D\python.exe" (
        call :TEST_PYTHON "%%D\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)

:: F. HKCU + HKLM registry (PythonCore)
for /f "tokens=2*" %%A in ('reg query "HKCU\Software\Python\PythonCore" /s /v "InstallPath" 2^>nul ^| findstr /i "REG_SZ REG_EXPAND_SZ"') do (
    set "REG_PY_DIR=%%B"
    if exist "!REG_PY_DIR!\python.exe" (
        call :TEST_PYTHON "!REG_PY_DIR!\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
    if exist "!REG_PY_DIR!python.exe" (
        call :TEST_PYTHON "!REG_PY_DIR!python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)
for /f "tokens=2*" %%A in ('reg query "HKLM\Software\Python\PythonCore" /s /v "InstallPath" 2^>nul ^| findstr /i "REG_SZ REG_EXPAND_SZ"') do (
    set "REG_PY_DIR=%%B"
    if exist "!REG_PY_DIR!\python.exe" (
        call :TEST_PYTHON "!REG_PY_DIR!\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
    if exist "!REG_PY_DIR!python.exe" (
        call :TEST_PYTHON "!REG_PY_DIR!python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)

:: G. Anaconda / Miniconda
set "CONDA_PATHS=%USERPROFILE%\anaconda3;%USERPROFILE%\miniconda3;%LOCALAPPDATA%\anaconda3;%LOCALAPPDATA%\miniconda3;C:\ProgramData\anaconda3;C:\ProgramData\miniconda3"
for %%P in (%CONDA_PATHS%) do (
    if exist "%%P\python.exe" (
        call :TEST_PYTHON "%%P\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)

:: ── 2. AUTO-INSTALL PYTHON IF NOT FOUND ─────────────────────────────────────
color 0E
echo.
echo [-] No working Python 3.8+ interpreter detected on this system.
echo [*] Starting automated Python installation...
echo.

where winget >nul 2>&1
if not errorlevel 1 (
    echo [*] Installing Python 3.11 via Windows Package Manager (winget)...
    winget install -e --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
    goto :REFRESH_ENV
)

echo [*] Downloading Python 3.11.9 installer via PowerShell...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Join-Path $env:TEMP 'py_installer.exe'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile $p; Start-Process $p -ArgumentList '/quiet InstallAllUsers=1 PrependPath=1 Include_pip=1' -Wait; Remove-Item $p -Force;"

:REFRESH_ENV
for /f "tokens=2*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "PATH=%%B;%PATH%"
for /f "tokens=2*" %%A in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "PATH=%%B;%PATH%"

call :TEST_PYTHON "python"
if defined PY_CMD goto :PYTHON_FOUND
call :TEST_PYTHON "py -3"
if defined PY_CMD goto :PYTHON_FOUND
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" (
        call :TEST_PYTHON "%%D\python.exe"
        if defined PY_CMD goto :PYTHON_FOUND
    )
)

color 0C
echo.
echo ===============================================================================
echo [!] Automatic Python setup could not complete.
echo Please install Python manually from: https://www.python.org/downloads/
echo (Check "Add python.exe to PATH" during installation, then re-run this script.)
echo ===============================================================================
echo.
pause
exit /b 1

:: ── 3. PYTHON VERIFIED ──────────────────────────────────────────────────────
:PYTHON_FOUND
color 0A
echo [+] Active Python interpreter found:
echo     %PY_CMD%
%PY_CMD% --version
echo.

:: ── 4. DEPENDENCY CHECK (pywebview is the only external package) ────────────
echo [*] Checking required packages (pywebview)...

%PY_CMD% -c "import importlib.util as u, sys; sys.exit(0 if u.find_spec('webview') is not None else 1)" >nul 2>&1
if not errorlevel 1 (
    echo [+] pywebview is already installed.
    goto :RUN_APP
)

echo [*] pywebview not found. Upgrading pip...
%PY_CMD% -m pip install --upgrade pip --quiet

echo [*] Installing pywebview (GUI dependency)...
%PY_CMD% -m pip install pywebview
if errorlevel 1 (
    color 0E
    echo [-] pip install failed. Retrying with --user fallback...
    %PY_CMD% -m pip install --user pywebview
    if errorlevel 1 (
        color 0C
        echo [!] Could not install pywebview. Check your network connection.
        pause
        exit /b 1
    )
)

echo [+] pywebview installed.
%PY_CMD% -m pip show pywebview | findstr /i "Version"

:: ── 5. LOCATE & LAUNCH idm_cleaner.py ───────────────────────────────────────
:RUN_APP
echo.
echo [*] Locating idm_cleaner.py...

set "TARGET_PY="
if exist "%~dp0idm_cleaner.py"          set "TARGET_PY=%~dp0idm_cleaner.py"
if not defined TARGET_PY if exist "idm_cleaner.py"              set "TARGET_PY=idm_cleaner.py"
if not defined TARGET_PY if exist "%CD%\idm_cleaner.py"          set "TARGET_PY=%CD%\idm_cleaner.py"
if not defined TARGET_PY if exist "%~dp0..\idm_cleaner.py"       set "TARGET_PY=%~dp0..\idm_cleaner.py"
if not defined TARGET_PY if exist "%USERPROFILE%\Desktop\idm_cleaner.py"           set "TARGET_PY=%USERPROFILE%\Desktop\idm_cleaner.py"
if not defined TARGET_PY if exist "%USERPROFILE%\OneDrive\Desktop\idm_cleaner.py"  set "TARGET_PY=%USERPROFILE%\OneDrive\Desktop\idm_cleaner.py"

if not defined TARGET_PY (
    for /f "delims=" %%F in ('dir /b /s "%~dp0idm_cleaner.py" 2^>nul') do (
        if exist "%%F" set "TARGET_PY=%%F"
    )
)

if not defined TARGET_PY (
    color 0E
    echo.
    echo [-] 'idm_cleaner.py' was not found in:
    echo     %~dp0
    echo.
    echo Python files currently in this directory:
    dir /b *.py 2>nul
    echo.
    echo [*] Place 'idm_cleaner.py' next to this .bat and try again.
    echo.
    pause
    exit /b 0
)

echo [+] Found: %TARGET_PY%
echo [*] Launching IDM Cleaner ^& Popup Killer...
echo ===============================================================================
echo.

%PY_CMD% "%TARGET_PY%"
set "APP_EXIT_CODE=%ERRORLEVEL%"

if not "%APP_EXIT_CODE%"=="0" (
    color 0C
    echo.
    echo ===============================================================================
    echo [!] idm_cleaner.py exited with error code: %APP_EXIT_CODE%
    echo ===============================================================================
    echo.
    pause
    exit /b %APP_EXIT_CODE%
) else (
    echo.
    echo [*] IDM Cleaner session ended cleanly.
    pause
)
exit /b 0

:: ── SUBROUTINES ─────────────────────────────────────────────────────────────

:: Verify a candidate runs and is Python 3.8+
:TEST_PYTHON
if defined PY_CMD exit /b 0
set "CANDIDATE=%~1"
%CANDIDATE% -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=%CANDIDATE%"
)
exit /b 0