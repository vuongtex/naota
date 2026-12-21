@echo off
chcp 65001 >nul
title Naota watchdog
REM Usage: naota-watchdog.bat install | uninstall | check | status
REM Brings Naota back when /health goes quiet. The work is in naota-watchdog.ps1, which keeps a
REM per-user Task Scheduler task (no admin rights needed).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0naota-watchdog.ps1" %1
