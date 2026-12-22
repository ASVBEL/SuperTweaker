@echo off
setlocal
set "ROOT_DIR=%~dp0"
if not "%~1"=="" (
    call "%ROOT_DIR%windows\run.bat" %*
    exit /b %errorlevel%
)

echo === SuperTweaker ^| Windows Launcher ===
echo   1. Auto-detect my Windows version and architecture (recommended)
echo   2. Preview dry-run for Windows 7 (32-bit x86)
echo   3. Preview dry-run for Windows 7 (64-bit x64)
echo   4. Preview dry-run for Windows 8.1 (64-bit x64)
echo   5. Preview dry-run for Windows 10 (64-bit x64)
echo   6. Preview dry-run for Windows 11 (64-bit x64)
echo   q. Quit
set /p choice="> "

if "%choice%"=="" goto :auto
if "%choice%"=="1" goto :auto
if "%choice%"=="2" goto :sim_win7_x86
if "%choice%"=="3" goto :sim_win7_x64
if "%choice%"=="4" goto :sim_win81_x64
if "%choice%"=="5" goto :sim_win10_x64
if "%choice%"=="6" goto :sim_win11_x64
if /i "%choice%"=="q" exit /b 0
echo [FAIL] Invalid choice: %choice%
exit /b 2

:sim_win7_x86
call "%ROOT_DIR%windows\run.bat" -DryRun -SimOS Win7 -SimArch x86
exit /b %errorlevel%

:sim_win7_x64
call "%ROOT_DIR%windows\run.bat" -DryRun -SimOS Win7 -SimArch x64
exit /b %errorlevel%

:sim_win81_x64
call "%ROOT_DIR%windows\run.bat" -DryRun -SimOS Win81 -SimArch x64
exit /b %errorlevel%

:sim_win10_x64
call "%ROOT_DIR%windows\run.bat" -DryRun -SimOS Win10 -SimArch x64
exit /b %errorlevel%

:sim_win11_x64
call "%ROOT_DIR%windows\run.bat" -DryRun -SimOS Win11 -SimArch x64
exit /b %errorlevel%

:auto
call "%ROOT_DIR%windows\run.bat"
exit /b %errorlevel%
