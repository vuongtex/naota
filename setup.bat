@echo off
chcp 65001 >nul
title NAOTA

REM setup.bat: cai va chay NAOTA trong mot cua so cmd hien tren man hinh.
REM Thu tu: Python, venv, thu vien, bon bo nao CLI, tu khoi dong, don cong 7777, chay server.
REM Ban cai mot lenh day du hon la install.ps1 (ban nay chi khac o cho hien cua so).
REM Moi loi dung giua chung deu di qua nhan :ket_thuc (giu cua so de doc, roi tra ma thoat).

echo(
call :vach
echo   NAOTA - cai dat va chay
call :vach
echo   Muon cai luon ca bon bo nao CLI
echo   (claude, codex, agy, grok) thi dung lenh mot lan:
echo     powershell -ExecutionPolicy Bypass -File install.ps1
call :vach
echo(

pushd "%~dp0"

python --version 1>nul 2>nul || goto :khong_co_python
if not exist .venv call :tao_venv

REM Phai dung lai khi pip loi. Chay tiep thi server van bat len, roi chet vi khong co
REM claude-agent-sdk, va nguoi dung chi thay loi "thieu SDK" o trang dang nhap, khong biet
REM goc la buoc cai thu vien nay (da gap that tren Windows).
REM --prefer-binary: goi nao khong co ban dung san cho Python nay thi lay ban moi nhat con co,
REM khong tu dich tu ma nguon.
echo [2/4] Dang cai thu vien Python...
call ".venv\Scripts\activate.bat"
pip install -r requirements.txt -q --prefer-binary || goto :pip_loi

REM Bon bo nao chay bang goi tra phi nguoi dung dang co (khong can mua API key). App khong tu
REM cai duoc chung, nen cai o day; cai nao hong thi bao mot dong roi di tiep, Naota van chay
REM bang bo nao dung API key. Hai cai dau di qua npm, hai cai sau la script rieng cua tung hang.
echo [3/4] Dang kiem bon bo nao CLI...
where /q npm && (
  call :mot_cli claude "Claude Code" npm @anthropic-ai/claude-code
  call :mot_cli codex "Codex - goi ChatGPT" npm @openai/codex
) || (
  echo     [!] Chua thay Node.js nen bo qua Claude Code va Codex.
  echo         Can hai bo nao nay thi cai Node LTS tu nodejs.org roi chay lai file nay.
)
call :mot_cli agy "Antigravity CLI cua Google" script https://antigravity.google/cli/install.ps1
call :mot_cli grok "Grok Build cua xAI" script https://x.ai/cli/install.ps1

REM Mac dinh bat tu khoi dong cung Windows: dang nhap may la Naota tu chay va tu mo dashboard.
REM Muon bo thi dat NAOTA_NO_AUTOSTART=1 truoc khi chay, hoac tat o trang Cai dat.
if not "%NAOTA_NO_AUTOSTART%"=="1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0naota-autostart.ps1" install >nul 2>&1 && echo     OK  Tu khoi dong cung Windows: DA BAT
)

echo [4/4] Don cong 7777...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":7777" ^| findstr "LISTENING"') do call :tat_pid %%p

echo(
call :vach
echo   NAOTA dang chay o: http://localhost:7777
echo   Chon bo nao o trang Chon Models, khong bat buoc co API key.
echo   Bam Ctrl+C de dung server.
call :vach
echo(

pushd server
python main.py

REM Toi dong nay la server da thoat: giu cua so lai de doc loi.
echo(
echo  [!] Server da dung. Loi neu co nam o phia tren.
set "_ma=0"
goto :ket_thuc

:khong_co_python
echo [LOI] May chua co Python. Tai o python.org, nho tick "Add to PATH" khi cai.
set "_ma=1"
goto :ket_thuc

:pip_loi
echo(
echo  [LOI] Khong cai duoc thu vien Python, Naota se thieu claude-agent-sdk va khong chay.
echo        Chay lenh nay de xem loi day du:
echo          .venv\Scripts\python.exe -m pip install -r requirements.txt
set "_ma=1"

:ket_thuc
echo(
pause
exit /b %_ma%

REM ---------------------------------------------------------------- ham phu

:vach
echo  ------------------------------------------
exit /b

:tao_venv
echo [1/4] Dang tao moi truong Python rieng .venv ...
python -m venv .venv
exit /b

:tat_pid
echo     Tat tien trinh dang giu cong, PID %1
taskkill /F /PID %1 >nul 2>&1
exit /b

REM :mot_cli  ten_lenh  "ten hien thi"  npm-hoac-script  goi_npm-hoac-url_script_cai
REM Da co lenh thi thoi. Cai hong thi bao mot dong, khong chan cac buoc sau; ham luon tra 0
REM de khoi "where npm && ( ... ) || ( ... )" o tren khong nhay nham sang nhanh "chua co Node".
REM Ten hien thi khong duoc co dau ngoac: no duoc echo trong khoi ( ... ), ma cmd thay %~2
REM truoc khi doc khoi, nen mot dau ")" se dong khoi qua som.
REM Nhanh script khong bao "hong" khi chua thay lenh: script cai ghi PATH vao registry, ma cua
REM so cmd nay khong doc lai PATH, nen chua thay chua chac la chua cai.
:mot_cli
where /q %1 && (
  echo     - %~2: da co
  exit /b 0
)
if /i "%3"=="script" goto :cai_script
echo     - %~2: dang cai bang npm install -g %4 ...
call npm install -g %4 >nul 2>&1 && (echo       OK) || echo       [!] Cai chua duoc. Luc khac cai tay: npm install -g %4
exit /b 0

:cai_script
echo     - %~2: dang chay script cai %4 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { irm %4 -UseBasicParsing | iex } catch { exit 1 }" >nul 2>&1 && (
  echo       Script cai da chay xong. Trang Chon Models van bao chua co thi khoi dong lai Naota.
) || echo       [!] Cai chua duoc. Cai tay: irm %4 ^| iex
exit /b 0
