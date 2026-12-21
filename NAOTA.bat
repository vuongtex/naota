@echo off
chcp 65001 >nul
title NAOTA
cd /d "%~dp0"

REM NAOTA.bat: mo NAOTA nhu mot app tren Windows (anh em voi NAOTA.app ben Mac).
REM Bam dup la server chay nen, khong co cua so den, va dashboard mo trong cua so rieng
REM (che do --app cua Edge hay Chrome: khong thanh dia chi, co nut rieng duoi taskbar).
REM Muon tu chay khi dang nhap may: naota-autostart.bat install.

if "%NAOTA_PORT%"=="" set NAOTA_PORT=7777
set "URL=http://127.0.0.1:%NAOTA_PORT%"

REM Hoi /health TRUOC. start-naota.vbs luon tat ban dang chay roi moi bat, nen bam dup lan
REM thu hai ma goi no thi mat het viec dang lam do. Server da len thi chi mo cua so.
curl -sf -m 2 -o nul %URL%/health 2>nul
if %errorlevel%==0 goto :mo_cua_so

echo Dang bat NAOTA chay nen (nhat ky: server\naota.log)...
wscript //nologo start-naota.vbs

REM Mo luc server chua len thi chi thay trang trang, nen cho no tra loi, toi da 45 lan.
REM Windows cu khong co curl: khong hoi duoc, cho 8 giay roi mo luon.
where curl >nul 2>&1
if not %errorlevel%==0 (
  timeout /t 8 >nul
  goto :mo_cua_so
)
set /a _lan=0
:cho_server
set /a _lan+=1
if %_lan% gtr 45 goto :mo_cua_so
timeout /t 1 >nul
curl -sf -m 2 -o nul %URL%/health 2>nul
if not %errorlevel%==0 goto :cho_server

:mo_cua_so
REM Thu lan luot: Edge (co san tren Windows 10/11), roi Chrome, cuoi cung trinh duyet mac dinh.
call :thu_mo "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" && goto :eof
call :thu_mo "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" && goto :eof
call :thu_mo "%ProgramFiles%\Google\Chrome\Application\chrome.exe" && goto :eof
call :thu_mo "%LocalAppData%\Google\Chrome\Application\chrome.exe" && goto :eof
start "" %URL%
goto :eof

REM :thu_mo "duong_dan_trinh_duyet"  co file thi mo cua so app va tra ma 0, khong thi tra 1.
:thu_mo
if not exist "%~1" exit /b 1
start "" "%~1" --app=%URL%
exit /b 0
