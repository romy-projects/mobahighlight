@echo off
REM MOBA Clipper — manual one-off run (also usable as Task Scheduler target)
REM Activates the venv, runs main.py, then pauses so you can see the result.

cd /d "%~dp0"
call .venv\Scripts\activate.bat
python main.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Pipeline finished with errors. Check the log for details.
) else (
    echo.
    echo [OK] All done. Output clips are in data\output_clips\
)
pause