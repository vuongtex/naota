@echo off
chcp 65001 >nul
title Khoi dong NAOTA
cd /d "%~dp0"

REM Moi viec (tat ban cu, bat server o cua so an) do start-naota.vbs lam. File nay chi goi no
REM roi noi cho nguoi dung biet mo dashboard o dau. Nhat ky: server\naota.log.
echo Dang bat NAOTA chay nen, khong mo cua so den (cong 7777)...
wscript //nologo start-naota.vbs

echo.
echo Xong. Khoang 10 giay nua mo http://localhost:7777 roi bam Ctrl+Shift+R.
echo (Tat server bang stop-naota.bat. Co loi thi xem file server\naota.log)
timeout /t 4 >nul
