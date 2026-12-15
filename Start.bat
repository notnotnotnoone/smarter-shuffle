@echo off
rem Double-click to start Smarter Shuffle.
cd /d "%~dp0"

rem Use the first Python that really runs: a launcher can list installs that were removed.
for %%P in (".venv\Scripts\python.exe" "py -3" "py -3.13" "py -3.12" "py -3.11" "python" "python3") do (
  call %%~P -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && (
    call %%~P start.py %*
    goto done
  )
)
echo Smarter Shuffle needs Python 3.11 or newer.
echo Install it from https://www.python.org/downloads/ then double-click Start.bat again.
pause
exit /b 1

:done
if errorlevel 1 pause
