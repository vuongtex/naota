@echo off
chcp 65001 >nul
title Chuan hoa cau truc Brain Default
cd /d "%~dp0"

REM Dua bo nao kieu cu ve cach xep moi: thu muc "brain" doi ten thanh "Brain Default", cac thu muc
REM con nam sat goc (agents, workflows, memory, skills). Moi buoc chi lam khi cho dich con trong,
REM nen chay lai bao nhieu lan cung khong de mat gi.

echo.
echo  ------------------------------------------
echo   Sap xep lai thu muc bo nao
echo   brain  -^>  Brain Default  (agents/ workflows/ memory/ skills/ nam o goc)
echo  ------------------------------------------
echo.
echo  [!] Tat server truoc khi chay (stop-naota.bat).
echo.
pause

if exist "brain" if not exist "Brain Default" (
  echo   - Doi ten: brain  -^>  Brain Default
  ren "brain" "Brain Default"
)

call :chuyen "Naota\agents" "agents"
call :chuyen "Naota\workflows" "workflows"
call :chuyen "Memory" "memory"

if not exist "Brain Default\skills" (
  echo   - Tao thu muc skills\  ^(cho de skill theo nhom^)
  mkdir "Brain Default\skills"
)

echo.
echo  Xong. Gio chay setup.bat de bat lai server.
echo.
pause
exit /b 0

REM :chuyen  tu  den   (ca hai tinh tu trong "Brain Default")
:chuyen
if exist "Brain Default\%~1" if not exist "Brain Default\%~2" (
  echo   - Chuyen: %~1  -^>  %~2
  move "Brain Default\%~1" "Brain Default\%~2" >nul
)
goto :eof
