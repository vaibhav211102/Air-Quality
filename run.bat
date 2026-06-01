@echo off
title AirQ Dashboard
color 0B
echo.
echo  ==========================================
echo    AirQ Dashboard - Starting...
echo  ==========================================
echo.

:: Set UTF-8 so emoji prints correctly
chcp 65001 > nul
set PYTHONIOENCODING=utf-8

:: Check Python
python --version > nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python not found. Please install Python 3.x
    pause
    exit /b 1
)

:: Install missing deps silently if needed
echo  Checking dependencies...
pip install flask pandas scikit-learn joblib numpy -q --exists-action i

echo  Starting backend + opening browser...
echo.
python app.py

echo.
echo  Server stopped.
pause
