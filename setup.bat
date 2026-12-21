@echo off
chcp 65001 >nul
title NAOTA

REM setup.bat: cai va chay NAOTA trong mot cua so cmd hien tren man hinh.
REM Thu tu: Python, venv, thu vien, bon bo nao CLI, tu khoi dong, don cong 7777, chay server.
REM Ban cai mot lenh day du hon la install.ps1 (ban nay chi khac o cho hien cua so).

echo.
echo  ------------------------------------------
echo   NAOTA - cai dat va chay
echo  ------------------------------------------
echo   Cai ca bon bo nao CLI trong mot lan
echo   (claude, codex, agy, grok) bang lenh:
echo     powershell -ExecutionPolicy Bypass -File install.ps1
echo  ------------------------------------------
echo.

cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 goto :khong_co_python

if exist ".venv" goto :da_co_venv
echo [1/4] Dang tao moi truong Python rieng .venv ...
python -m venv .venv
:da_co_venv

REM Phai dung lai khi pip loi. Chay tiep thi server van bat len, roi chet vi khong co
REM claude-agent-sdk, va nguoi dung chi thay loi "thieu SDK" o trang dang nhap, khong biet
REM goc la buoc cai thu vien nay (da gap that tren Windows).
echo [2/4] Dang cai thu vien Python...
call .venv\Scripts\activate.bat
REM --prefer-binary: goi nao khong co ban dung san cho Python nay thi lay ban moi nhat con co,
REM khong tu dich tu ma nguon.
pip install -r requirements.txt -q --prefer-binary
if errorlevel 1 goto :pip_loi

REM Bon bo nao chay bang goi tra phi nguoi dung dang co (khong can mua API key). App khong tu
REM cai duoc chung, nen cai o day. Khong cai duoc cai nao thi bao mot dong roi di tiep:
REM Naota van chay bang bo nao dung API key.
echo [3/4] Dang kiem bon bo nao CLI...
where npm >nul 2>&1
if errorlevel 1 (
  echo     [!] May chua co Node.js, bo qua Claude Code va Codex.
  echo         Can hai bo nao nay thi cai Node LTS tu nodejs.org roi chay lai file nay.
) else (
  call :cai_cli @anthropic-ai/claude-code claude "Claude Code"
  call :cai_cli @openai/codex codex "Codex - goi ChatGPT"
)
REM agy va grok khong co tren npm, moi hang co script cai rieng.
call :cai_script agy "Antigravity CLI cua Google" https://antigravity.google/cli/install.ps1
call :cai_script grok "Grok Build cua xAI" https://x.ai/cli/install.ps1

REM Mac dinh bat tu khoi dong cung Windows: dang nhap may la Naota tu chay va tu mo dashboard.
REM Muon bo thi dat NAOTA_NO_AUTOSTART=1 truoc khi chay, hoac tat o trang Cai dat.
if not "%NAOTA_NO_AUTOSTART%"=="1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0naota-autostart.ps1" install >nul 2>&1
  if not errorlevel 1 echo     OK  Tu khoi dong cung Windows: DA BAT
)

echo [4/4] Don cong 7777...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":7777" ^| findstr "LISTENING"') do (
  echo     Tat tien trinh dang giu cong, PID %%p
  taskkill /F /PID %%p >nul 2>&1
)

echo.
echo  ------------------------------------------
echo   Mo NAOTA o: http://localhost:7777
echo   Chon bo nao o trang Models, khong bat buoc co API key.
echo   Bam Ctrl+C de dung server.
echo  ------------------------------------------
echo.

cd server
python main.py

REM Den day la server da thoat. Giu cua so lai de doc loi.
echo.
echo  [!] Server da dung. Loi neu co nam o phia tren.
pause
exit /b 0

:khong_co_python
echo [LOI] May chua co Python. Tai o python.org, nho tick "Add to PATH" khi cai.
echo.
pause
exit /b 1

:pip_loi
echo.
echo  [LOI] Khong cai duoc thu vien Python, Naota se thieu claude-agent-sdk va khong chay.
echo        Chay lenh nay de xem loi day du:
echo          .venv\Scripts\python.exe -m pip install -r requirements.txt
echo.
pause
exit /b 1

REM ---------------------------------------------------------------- ham phu
REM :cai_cli  goi_npm  ten_lenh  "ten hien thi"
REM Co roi thi thoi; cai hong thi bao mot dong, khong chan cac buoc sau.
REM Ten hien thi khong duoc co dau ngoac: no duoc echo trong khoi if (...), va cmd thay %~3
REM truoc khi doc khoi, nen mot dau ")" se dong khoi qua som.
:cai_cli
where %2 >nul 2>&1
if not errorlevel 1 (
  echo     - %~3: da co
  goto :eof
)
echo     - %~3: dang cai bang npm install -g %1 ...
call npm install -g %1 >nul 2>&1
if errorlevel 1 (
  echo       [!] Cai chua duoc. Luc khac cai tay: npm install -g %1
) else (
  echo       OK
)
goto :eof

REM :cai_script  ten_lenh  "ten hien thi"  url_script_cai
REM Cung luat ten hien thi nhu tren. Khong bao "hong" khi chua thay lenh: script cai ghi PATH
REM vao registry, ma cua so cmd nay khong doc lai PATH, nen chua thay chua chac la chua cai.
:cai_script
where %1 >nul 2>&1
if not errorlevel 1 (
  echo     - %~2: da co
  goto :eof
)
echo     - %~2: dang chay script cai %3 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { irm %3 -UseBasicParsing | iex } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
  echo       [!] Cai chua duoc. Cai tay: irm %3 ^| iex
) else (
  echo       Script cai da chay xong. Trang Models van bao chua co thi khoi dong lai Naota.
)
goto :eof
