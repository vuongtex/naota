# ============================================================
# NAOTA - the script Naota-Setup.exe runs once it has copied its handful of files.
#
#   powershell -ExecutionPolicy Bypass -File bootstrap.ps1 [-Dir <folder>] [-LogFile <path>]
#
# What it does: makes sure Git is there (winget, or else the official Git for Windows
# installer), clones Naota into %USERPROFILE%\Naota (an existing clone is kept), then hands
# over to install.ps1 -NoStart for Python, Node, the four CLI brains, the venv, .env and
# starting at login. The wizard's last page opens the app.
#
# Why a GIT CLONE rather than unpacking files carried in the .exe: the app's Update button
# runs server/updater.py, which updates with git fetch + merge and undoes with git reset.
# Unpacked files would install fine and then never update again. Cloning also keeps the .exe
# from aging: it always installs the current release.
#
# Why %USERPROFILE%\Naota rather than Program Files: the brain (notes, memory, settings) lives
# in that folder. It has to be writable without admin rights, easy to find, and it has to
# outlive an uninstall.
#
# NO WINDOW OF ITS OWN: the wizard runs this file hidden and shows each printed line in the
# Setup window (naota-setup.iss, ExecAndLogOutput). So nothing here may wait for a key (the
# wizard passes -NoPause and stdin is empty), and every outside program goes through
# Invoke-Capped, which waits for that single process and stops it after a time limit. Before
# that, an error sat waiting for Enter in a black window behind the wizard, and the wizard
# seemed frozen forever.
#
# Plain ASCII only: Windows PowerShell 5.1 reads a file with no BOM in the ANSI code page.
# ============================================================
param(
  [string]$Dir = (Join-Path $env:USERPROFILE "Naota"),
  [string]$Repo = "https://github.com/vuongtex/naota.git",
  [string]$Branch = "main",
  [string]$LogFile = "",
  [switch]$SkipCli,   # handed on to install.ps1 (the CI smoke test skips third-party CLI installers)
  [switch]$NoPause    # never wait for Enter (CI); a wizard run waits, so errors stay on screen
)

$ErrorActionPreference = "Continue"
# Windows PowerShell 5.1 draws a progress bar that slows Invoke-WebRequest about ten times,
# and the 65 MB Git download then looked like it had stopped.
$ProgressPreference = "SilentlyContinue"
# UTF-8 with no BOM: the wizard reads these lines as UTF-8, and a BOM would put a stray
# character at the top of its log.
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
try { $Host.UI.RawUI.WindowTitle = "NAOTA - cai dat" } catch { }
if ($LogFile) { try { Start-Transcript -Path $LogFile -Force | Out-Null } catch { } }

function Line($t) { Write-Host $t }
function Step($n, $t) { Write-Host "" ; Write-Host "[$n] $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "    OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "    [!] $t" -ForegroundColor Yellow }
function Err($t) { Write-Host "    [LOI] $t" -ForegroundColor Red }
function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Refresh-Path {
  $m = [Environment]::GetEnvironmentVariable("Path", "Machine")
  $u = [Environment]::GetEnvironmentVariable("Path", "User")
  $env:PATH = (@($m, $u) | Where-Object { $_ }) -join ";"
  # A per-user Git for Windows lands in one of these folders, which are not always on PATH yet.
  foreach ($g in @((Join-Path $env:ProgramFiles "Git\cmd"), (Join-Path $env:LOCALAPPDATA "Programs\Git\cmd"))) {
    if ((Test-Path $g) -and ($env:PATH -notlike "*$g*")) { $env:PATH = "$env:PATH;$g" }
  }
}

# Starts one outside program and waits for that process alone, for at most $Minutes.
#   - `tool | Out-Null` and `-Wait` would also wait for any helper the tool leaves running
#     (it keeps the output pipe open), and one such helper once froze the whole setup.
#   - With no limit, an installer stuck on a question no one can see would never return.
# -Quiet sends the output to temp files instead: winget repaints its progress bar thousands of times.
# Gives back the exit code, -1 if the program would not start, -2 if it ran out of time.
function Invoke-Capped {
  param([string]$File, [string]$Arguments, [int]$Minutes = 20, [switch]$Quiet)
  $sp = @{ FilePath = $File; ArgumentList = $Arguments; NoNewWindow = $true; PassThru = $true }
  $tmp = @()
  if ($Quiet) {
    $tmp = @([IO.Path]::GetTempFileName(), [IO.Path]::GetTempFileName())
    $sp.RedirectStandardOutput = $tmp[0]
    $sp.RedirectStandardError = $tmp[1]
  }
  $code = -1
  try {
    $p = Start-Process @sp
    $null = $p.Handle   # PS 5.1 only fills ExitCode if the handle was read before the process exited
    if ($p.WaitForExit($Minutes * 60000)) {
      $code = $p.ExitCode
    } else {
      & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null
      Warn "Qua $Minutes phut chua xong, da dung buoc nay: $File"
      $code = -2
    }
  } catch {
    Warn "Khong chay duoc $File ($($_.Exception.Message))"
  }
  foreach ($t in $tmp) { Remove-Item $t -Force -ErrorAction SilentlyContinue }
  return $code
}

function Finish($code) {
  if ($LogFile) { try { Stop-Transcript | Out-Null } catch { } }
  if ($code -ne 0) {
    Line ""
    Err "Cai dat chua xong. Doc cac dong mau do o tren de biet thieu gi."
    if ($LogFile) { Line "    Nhat ky: $LogFile" }
    Line "    Sua xong thi chay lai Naota-Setup.exe, cac buoc da xong se duoc bo qua."
    if (-not $NoPause) { Read-Host "Nhan Enter de dong cua so nay" | Out-Null }
  } else {
    Line ""
    Ok "Xong. Lan sau mo Naota bang bieu tuong NAOTA tren Desktop hoac Start menu."
    if (-not $NoPause) { Start-Sleep -Seconds 3 }
  }
  exit $code
}

Line ""
Line " =========================================="
Line "  NAOTA - kiem tra va cai nhung gi may con thieu"
Line "  Thu muc cai: $Dir"
Line " =========================================="

# ---------------------------------------------------------------- [A] Git
Step "A" "Kiem tra Git (de nut Cap nhat trong app hoat dong)"
Refresh-Path
if (-not (Have "git")) {
  if (Have "winget") {
    Line "    Chua co Git, dang cai bang winget (1-3 phut)..."
    Line "    Neu Windows hien bang hoi quyen thi bam Yes."
    Invoke-Capped -File (Get-Command winget).Source -Quiet -Arguments "install -e --id Git.Git --source winget --accept-source-agreements --accept-package-agreements" | Out-Null
    Refresh-Path
  }
}
if (-not (Have "git")) {
  # No winget (an older Windows 10 without App Installer): take the latest official 64-bit
  # installer and run it silently, per user, so no admin rights are needed.
  try {
    Line "    Dang tai Git for Windows (khoang 65 MB)..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/git-for-windows/git/releases/latest" -UseBasicParsing -TimeoutSec 60
    $asset = $rel.assets | Where-Object { $_.name -match "^Git-[0-9.]+-64-bit\.exe$" } | Select-Object -First 1
    if ($asset) {
      $out = Join-Path $env:TEMP $asset.name
      Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $out -UseBasicParsing
      Line "    Dang cai Git..."
      Invoke-Capped -File $out -Arguments "/VERYSILENT /NORESTART /NOCANCEL /SP- /SUPPRESSMSGBOXES /CURRENTUSER" | Out-Null
      Refresh-Path
    }
  } catch {
    Warn "Khong tai duoc Git: $($_.Exception.Message)"
  }
}
if (-not (Have "git")) {
  Err "Chua co Git. Cai Git o https://git-scm.com/download/win roi chay lai Naota-Setup.exe."
  Finish 1
}
Ok ((git --version) 2>&1)

# ---------------------------------------------------------------- [B] source code
Step "B" "Tai Naota ve may"
if (Test-Path (Join-Path $Dir ".git")) {
  # Running setup again (to repair, or after a step failed) must leave an existing clone alone:
  # the user's brain is in it, and updates come through the Update button.
  Ok "Da co ban Naota o $Dir, giu nguyen (cap nhat bang nut Cap nhat trong app)"
} else {
  if ((Test-Path $Dir) -and (Get-ChildItem -Force $Dir | Select-Object -First 1)) {
    Err "Thu muc $Dir da co file nhung khong phai ban Naota tai bang git."
    Line "    Doi ten hoac chuyen thu muc do di cho khac, roi chay lai Naota-Setup.exe."
    Finish 1
  }
  # blob:none brings every commit but fetches file contents only as needed. The updater merges
  # and rolls back on that history, which a --depth clone may refuse.
  Line "    Dang tai ma nguon Naota (1-2 phut)..."
  git clone --filter=blob:none --branch $Branch $Repo $Dir
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $Dir "install.ps1"))) {
    Err "Khong tai duoc Naota tu $Repo (kiem tra mang Internet)."
    Finish 1
  }
  Ok "Da tai ve $Dir"
}

# ---------------------------------------------------------------- [C] install
Step "C" "Cai Python, Node, cac bo nao AI va thu vien (vai phut, lan dau lau hon)"
$inst = Join-Path $Dir "install.ps1"
$instArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$inst`" -NoStart"
if ($SkipCli) { $instArgs += " -SkipCli" }
# Not `& powershell ... | Out-Host`: a pipeline keeps waiting until the last helper process
# install.ps1 left behind lets go of the pipe. Invoke-Capped waits for install.ps1 alone, and
# its lines still reach the wizard, since the child writes to the same output.
$instCode = Invoke-Capped -File (Join-Path $PSHOME "powershell.exe") -Arguments $instArgs -Minutes 120
if ($instCode -ne 0) {
  Err "Buoc cai dat bao loi (ma $instCode)."
  Finish 1
}

Finish 0
