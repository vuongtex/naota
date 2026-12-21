@echo off
chcp 65001 >nul
title Xoa mat khau Naota
cd /d "%~dp0"
REM Quen mat khau Naota: chay file nay roi dat mat khau moi o trang Tai khoan.
REM Viec xoa do tools\reset_auth.py lam (reset-auth.command tren Mac goi cung file). Cai dat lan
REM dau (setup_done) van giu, nen trang chon bo nao khong hien lai.
if exist ".venv\Scripts\python.exe" goto :xoa
echo Chua co .venv\Scripts\python.exe - cai Naota cho xong roi chay lai file nay.
echo No .venv\Scripts\python.exe yet - finish installing Naota, then run this again.
pause
exit /b 1

:xoa
".venv\Scripts\python.exe" "tools\reset_auth.py"
echo.
pause
