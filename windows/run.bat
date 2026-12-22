@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "PS_EXE="

rem Prefer PowerShell 7 if installed
where pwsh >nul 2>&1
if %errorlevel%==0 set "PS_EXE=pwsh"

if not defined PS_EXE (
    rem 32-bit cmd on 64-bit Windows: use the real 64-bit PowerShell via Sysnative
    rem so HKLM writes are not redirected to Wow6432Node.
    if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" (
        set "PS_EXE=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
    ) else (
        set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
    )
)

"%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%win-boost.ps1" %*
set "RC=%errorlevel%"
if not "%RC%"=="0" (
    echo.
    echo [SuperTweaker] win-boost exited with code %RC%.
    echo %cmdcmdline% | find /i "%~nx0" >nul 2>&1
    if not errorlevel 1 pause
)
exit /b %RC%
