@echo off
setlocal
if /i "%~1"=="on" goto start
if "%~1"=="" goto start
if /i "%~1"=="off" (
  echo No monitored session is active here.
  exit /b 0
)
if /i "%~1"=="fix" goto inactive
if /i "%~1"=="explain" goto inactive
python -B "%~dp0fix.py" %*
exit /b %errorlevel%
:inactive
echo Start monitoring with wtf on before running your command.
exit /b 1
:start
"%~dp0enable.cmd"
