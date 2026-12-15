@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo  [ERROR] Python not found.
    echo  Please install Python 3.8+ and enable "Add python.exe to PATH".
    echo  Then double-click this file again.
    echo.
    pause
    exit /b 10
)

echo.
echo  ============================================================
echo   BaiZiWen:JieCi  -  one-click text-only mirror
echo   Target: https://tangjyy.com
echo  ============================================================
echo.

python -u mirror.py %*
set "EXITCODE=%errorlevel%"

echo.
echo  ============================================================
echo   Done. Exit code = %EXITCODE%  (0 = success)
echo   Output saved to snapshots\TIMESTAMP\  (all-ASCII name).
echo  ============================================================
echo.
pause
endlocal
