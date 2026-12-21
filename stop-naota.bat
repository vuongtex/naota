@echo off
chcp 65001 >nul
title Dung NAOTA
echo Dang tat NAOTA...
REM Viec tim va tat tien trinh nam o stop-naota.ps1 (python chay server\main.py va ai giu cong 7777).
REM Dung them "timeout" o day la hong: start-naota.vbs goi file nay o cua so an, va timeout bao
REM "Input redirection is not supported".
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-naota.ps1"
REM Ban cu chay server trong cua so cmd ten "NAOTA..."; dong not neu con sot.
taskkill /F /FI "IMAGENAME eq cmd.exe" /FI "WINDOWTITLE eq NAOTA*" >nul 2>&1
echo Da tat.
exit /b 0
