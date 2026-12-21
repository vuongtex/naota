@echo off
chcp 65001 >nul
title Chuan hoa cau truc Brain Default
pushd "%~dp0"

REM Dua bo nao kieu cu ve cach xep moi: thu muc "brain" doi ten thanh "Brain Default", cac thu muc
REM con nam sat goc (agents, workflows, memory, skills). Moi buoc chi lam khi cho dich con trong,
REM nen chay lai bao nhieu lan cung khong de mat gi.

set "BD=Brain Default"

echo(
echo  ------------------------------------------
echo   Sap xep lai thu muc bo nao
echo   brain  -^>  Brain Default  (agents/ workflows/ memory/ skills/ nam o goc)
echo  ------------------------------------------
echo(
echo  [!] Tat server truoc khi chay (stop-naota.bat).
echo(
pause

call :doi_ten

REM Moi cap: cho cu, cho moi (ca hai tinh tu trong "Brain Default"), khong co dau cach.
for %%c in ("Naota\agents agents" "Naota\workflows workflows" "Memory memory") do call :chuyen %%~c

if not exist "%BD%\skills" call :tao_skills

echo(
echo  Xong. Gio chay setup.bat de bat lai server.
echo(
pause
exit /b 0

REM ---------------------------------------------------------------- ham phu

:doi_ten
if exist "%BD%" exit /b
if not exist brain exit /b
echo   - Doi ten: brain  -^>  Brain Default
ren brain "%BD%"
exit /b

:chuyen
if exist "%BD%\%2" exit /b
if not exist "%BD%\%1" exit /b
echo   - Chuyen: %1  -^>  %2
move "%BD%\%1" "%BD%\%2" >nul
exit /b

:tao_skills
echo   - Tao thu muc skills\  (cho de skill theo nhom)
md "%BD%\skills"
exit /b
