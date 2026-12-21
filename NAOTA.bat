@echo off
chcp 65001 >nul
title NAOTA
cd /d "%~dp0"

REM NAOTA.bat: mo NAOTA nhu mot app tren Windows (anh em voi NAOTA.app ben Mac).
REM Bam dup la server chay nen, khong co cua so den, va dashboard mo trong cua so rieng
REM (che do --app cua Edge hay Chrome: khong thanh dia chi, co nut rieng duoi taskbar).
REM Muon tu chay khi dang nhap may: naota-autostart.bat install.

if not defined NAOTA_PORT set "NAOTA_PORT=7777"
set "URL=http://127.0.0.1:%NAOTA_PORT%"
set "HEALTH=%URL%/health"

REM Hoi HEALTH TRUOC. start-naota.vbs luon tat ban dang chay roi moi bat, nen bam dup lan
REM thu hai ma goi no thi mat het viec dang lam do. Server da len thi chi mo cua so.
call :song && goto :mo_cua_so

echo Dang bat NAOTA chay nen (nhat ky: server\naota.log)...
wscript //nologo start-naota.vbs

REM Mo luc server chua len thi chi thay trang trang, nen cho no tra loi, toi da 45 lan, moi lan
REM mot giay. Windows cu khong co curl: khong hoi duoc, cho 8 giay roi mo luon.
where curl 1>nul 2>nul || (timeout /t 8 >nul & goto :mo_cua_so)
set /a _lan=1
:cho
timeout /t 1 >nul
call :song && goto :mo_cua_so
set /a _lan+=1
if not %_lan% gtr 45 goto :cho

:mo_cua_so
REM Thu lan luot: Edge (co san tren Windows 10/11), roi Chrome, cuoi cung trinh duyet mac dinh.
REM Vong for dung lai o trinh duyet dau tien co tren may (goto thoat khoi vong).
for %%b in (
  "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%LocalAppData%\Google\Chrome\Application\chrome.exe"
) do if exist %%b (
  start "" %%b --app=%URL%
  goto :eof
)
start "" %URL%
goto :eof

REM :song  tra 0 khi server tra loi HEALTH trong 2 giay.
:song
curl -sf -m 2 -o nul %HEALTH% 2>nul
exit /b
