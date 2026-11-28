@echo off
setlocal
REM ===== Build CorridorKey.exe =====
REM Put this .bat, corridorkey_gui.py and corridorkey.ico in the CorridorKey2.0 repo root
REM (the folder that contains infer.py), then double-click this file.
cd /d "%~dp0"

set "PY=python"
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
echo Using: %PY%

"%PY%" -m pip install --upgrade pyinstaller PyQt6
if errorlevel 1 goto :fail

"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name CorridorKey --icon corridorkey.ico corridorkey_gui.py
if errorlevel 1 goto :fail

copy /y "dist\CorridorKey.exe" "CorridorKey.exe" >nul
echo.
echo Done!  CorridorKey.exe is now next to infer.py.
echo Double-click it, or right-click it ^> Send to ^> Desktop (create shortcut).
pause
exit /b 0

:fail
echo.
echo Build failed - scroll up for the error.
pause
exit /b 1
