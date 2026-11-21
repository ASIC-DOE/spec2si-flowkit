@echo off
setlocal

set "hub=%~dp0browse\hub.py"
if not exist "%hub%" (
    echo Spec2Si hub not found at "%hub%".
    if "%~1"=="" pause
    exit /b 2
)

set "python=python.exe"
where.exe python.exe >nul 2>&1
if errorlevel 1 (
    where.exe py.exe >nul 2>&1
    if errorlevel 1 (
        echo Python is required to open the Spec2Si hub.
        if "%~1"=="" pause
        exit /b 2
    )
    set "python=py.exe"
)

"%python%" "%hub%" %*
set "result=%errorlevel%"
if not "%result%"=="0" if "%~1"=="" pause
exit /b %result%
