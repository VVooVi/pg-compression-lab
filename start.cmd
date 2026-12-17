@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
set "PY=local-tools\python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -B -X utf8 -u main.py %*
set "RESULT=%ERRORLEVEL%"
popd
if "%~1"=="" pause
exit /b %RESULT%
