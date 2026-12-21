@echo off
chcp 65001 >nul
title Tu khoi dong NAOTA
REM Cach dung: naota-autostart.bat install | uninstall | status
REM Bat thi moi lan dang nhap Windows, Naota tu chay nen va mo dashboard. Phan viec that nam o
REM naota-autostart.ps1: ghi hoac xoa muc "Naota" trong HKCU Run, khong can quyen admin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0naota-autostart.ps1" %1
