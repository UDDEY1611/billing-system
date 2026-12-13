@echo off
title Restaurant POS Billing System
color 0A
cls
echo ======================================================================
echo   RESTAURANT BILLING ^& POS SYSTEM
echo ======================================================================
echo.
echo   [1/2] Initializing environment...
echo   [2/2] Launching server on http://localhost:8080 ...
echo.
echo   Keep this window open while using the POS system.
echo   Your default web browser will open automatically.
echo.
echo ======================================================================
echo.

cd /d "%~dp0"
python main.py

pause
