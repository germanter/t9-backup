@echo off
rem T9 Backup - builds dist\T9.exe (Windows, Python 3.11+ on PATH)
rem Every run replaces the old exe. A running T9 is closed first, because
rem Windows does not let a running exe be overwritten.
setlocal
cd /d "%~dp0"

if not exist .venv (
    echo [T9] creating virtual environment...
    python -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt || goto :fail

echo [T9] running tests...
python -m pytest -q tests\test_core.py tests\test_style.py tests\test_ui.py tests\test_pg_remote.py || goto :fail

echo [T9] removing the old exe...
taskkill /IM T9.exe /F >nul 2>&1
set tries=0
:remove_old
if not exist dist\T9.exe goto :old_removed
del /f /q dist\T9.exe >nul 2>&1
if not exist dist\T9.exe goto :old_removed
set /a tries+=1
if %tries% geq 15 goto :locked
rem wait 1 s for Windows to release the file (ping works where timeout cannot)
ping -n 2 127.0.0.1 >nul
goto :remove_old
:old_removed

echo [T9] building...
pyinstaller build\t9.spec --noconfirm --clean --distpath dist --workpath build\work || goto :fail
if not exist dist\T9.exe goto :fail

echo.
echo [T9] done: %cd%\dist\T9.exe
exit /b 0

:locked
echo [T9] dist\T9.exe is still in use by another program and could not be replaced.
echo [T9] Close whatever holds it (an Explorer preview, antivirus scan) and run build.bat again.
goto :fail

:fail
echo [T9] build failed.
exit /b 1
