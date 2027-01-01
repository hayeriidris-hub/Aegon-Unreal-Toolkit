@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Install Python 3.9 or newer from python.org, then try again.
    pause
    exit /b 1
  )
  set "PY=python"
)
echo Aegon Unreal Toolkit 0.1.0
echo 1. Audit Unreal project
echo 2. Analyze frame-time CSV
set /p "MODE=Select 1 or 2: "
if "%MODE%"=="1" goto audit
if "%MODE%"=="2" goto fps
exit /b 1
:audit
set /p "TARGET=Paste project folder or .uproject path (without quotes): "
set "TARGET=%TARGET:"=%"
%PY% aegon.py audit "%TARGET%"
goto finish
:fps
set /p "TARGET=Paste CSV path (without quotes): "
set "TARGET=%TARGET:"=%"
%PY% aegon.py fps "%TARGET%"
:finish
pause
