@echo off
chcp 65001 >nul
title CutOnce
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0cai-dat.ps1" %*
if errorlevel 1 echo.
pause
