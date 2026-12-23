@echo off
setlocal
set "ROOT=%~dp0"
set "BIN=%ROOT%desktop\supertweaker.exe"
if exist "%BIN%" (
  "%BIN%" %*
  exit /b %ERRORLEVEL%
)
where go >nul 2>&1
if %errorlevel%==0 (
  cd /d "%ROOT%desktop"
  go run . %*
  exit /b %ERRORLEVEL%
)
echo Build the desktop app first: cd desktop ^& go build -o supertweaker.exe .
exit /b 1
