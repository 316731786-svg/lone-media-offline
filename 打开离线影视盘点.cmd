@echo off
setlocal
set "PY=%LocalAppData%\Programs\Python\Python311\pythonw.exe"
if exist "%PY%" (
    start "" "%PY%" -I -S -B "%~dp0offline.py"
    exit /b
)
pushd "%SystemRoot%\System32"
python -I -S -B "%~dp0offline.py"
if errorlevel 1 pause
popd
