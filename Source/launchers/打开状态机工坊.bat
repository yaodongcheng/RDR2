@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem ---- resolve project root (folder that has tools\rdr2_event_studio.py) ----
set "PROJ="
for %%R in ("%~dp0." "%~dp0.." "%~dp0..\..") do (
  if not defined PROJ if exist "%%~fR\tools\rdr2_event_studio.py" set "PROJ=%%~fR"
)
if not defined PROJ if exist "D:\BrainMaker\???2????\tools\rdr2_event_studio.py" set "PROJ=D:\BrainMaker\???2????"
if not defined PROJ (
  echo [ERROR] Cannot find tools\rdr2_event_studio.py
  echo         Put this bat in the project root or in launchers\ next to it.
  pause
  exit /b 1
)
cd /d "%PROJ%"

rem ---- pick python ----
set "PY="
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERROR] No Python found. Install Python 3 and add it to PATH.
  pause
  exit /b 1
)

rem ---- stop an old studio: only python.exe whose command line runs rdr2_event_studio.py ----
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*rdr2_event_studio.py*' } | ForEach-Object { Write-Host ('  stop old studio PID ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force }"
rem ---- make sure the port is free (last resort) ----
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8792 " ^| findstr LISTENING') do taskkill /PID %%a /F >nul 2>nul

set "PORT=8792"
set "URL=http://127.0.0.1:%PORT%/"
echo ============================================================
echo   RDR2 event studio - multi-state machines
echo ------------------------------------------------------------
echo   URL   : %URL%
echo   Root  : %PROJ%
echo   Python: %PY%
echo ------------------------------------------------------------
echo   A server window will open. Close it to stop the studio.
echo ============================================================
echo.

start "RDR2 event studio %PORT%" /D "%PROJ%" cmd /c "%PY% -X utf8 tools\rdr2_event_studio.py --port %PORT%"

rem ---- wait until the server answers (max ~30s), then open the page ----
set /a TRIES=0
:wait
set /a TRIES+=1
%PY% -c "import socket,sys;s=socket.socket();s.settimeout(0.5);sys.exit(0 if s.connect_ex(('127.0.0.1',%PORT%))==0 else 1)" >nul 2>nul
if not errorlevel 1 goto ready
if %TRIES% GEQ 30 goto timeout
ping -n 2 127.0.0.1 >nul
goto wait

:timeout
echo [WARN] Studio did not answer in 30s; opening the page anyway.
:ready
start "" "%URL%"
echo Opened: %URL%
exit /b 0