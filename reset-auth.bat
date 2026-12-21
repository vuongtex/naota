@echo off
chcp 65001 >nul
title Xoa mat khau Naota
cd /d "%~dp0"
REM Bo mat khau dang nhap Naota de dat lai tu trang Tai khoan. Viec that do tools\reset_auth.py lam,
REM reset-auth.command tren macOS cung goi file do. setup_done duoc giu, nen bo cai dat lan dau khong hien lai.
if not exist ".venv\Scripts\python.exe" (
  echo Khong thay .venv\Scripts\python.exe - hay cai Naota xong truoc.
  echo .venv\Scripts\python.exe not found - finish installing Naota first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "tools\reset_auth.py"
echo.
pause
