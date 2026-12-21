# ============================================================
# bootstrap.ps1: what Naota-Setup.exe runs after copying its few files.
#
#   powershell -ExecutionPolicy Bypass -File bootstrap.ps1 [-Dir <folder>] [-LogFile <path>]
#
#   [A] Git: present already, else winget, else the official Git for Windows installer.
#   [B] Naota: git clone into %USERPROFILE%\Naota (a clone already there is left alone).
#   [C] everything else: install.ps1 -NoStart (Python, Node, the four CLI brains, the venv,
#       .env, start with Windows). The last wizard page opens the app.
#
# A git clone, not files unpacked from the .exe, because the Update button in the app runs
# server/updater.py, which moves forward with git fetch + merge and back with git reset.
# Unpacked files would install and then never update. And the .exe never goes stale: it
# always installs the current release.
#
# %USERPROFILE%\Naota, not Program Files, because the brain (notes, memory, settings) lives
# in that folder: it must be writable without admin rights, easy to find, and it must stay
# after an uninstall.
#
# No console of its own: the wizard runs this script hidden and shows each line it prints
# (naota-setup.iss, ExecAndLogOutput). So nothing may wait for a key (the wizard passes
# -NoPause, and stdin is empty) and every outside program runs through Invoke-Capped, which
# waits for that one process and stops it at a time limit. Earlier, an error waited for Enter
# in a black window behind the wizard, and the wizard looked frozen for ever.
#
# ASCII only: Windows PowerShell 5.1 reads a file without a BOM in the ANSI code page.
# ============================================================
param(
  [string]$Dir = (Join-Path $env:USERPROFILE "Naota"),
  [string]$Repo = "https://github.com/vuongtex/naota.git",
  [string]$Branch = "main",
  [string]$LogFile = "",
  [switch]$SkipCli,   # passed on to the installer (the CI smoke test skips third-party CLIs)
  [switch]$NoPause    # never wait for Enter (CI); without it errors stay on screen
)

$ErrorActionPreference = "Continue"
# The PS 5.1 progress bar makes Invoke-WebRequest about ten times slower; the 65 MB Git
# download looked stopped.
$ProgressPreference = "SilentlyContinue"
# UTF-8 without a BOM: the wizard decodes these lines as UTF-8, and a BOM would leave an odd
# character at the top of its log.
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
try { $Host.UI.RawUI.WindowTitle = "NAOTA - cai dat" } catch { }
if ($LogFile) { try { Start-Transcript -Path $LogFile -Force | Out-Null } catch { } }

# Output helpers. The wizard reads the "[A]", "[B]" and "[LOI]" prefixes, keep them.
function Line($t) { Write-Host $t }
function Step($n, $t) { Write-Host ""; Write-Host "[$n] $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "    OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "    [!] $t" -ForegroundColor Yellow }
function Err($t) { Write-Host "    [LOI] $t" -ForegroundColor Red }
function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# PATH as the registry has it now, plus the two places a per-user Git for Windows goes, which
# are not always on PATH yet.
function Refresh-Path {
  $parts = @([Environment]::GetEnvironmentVariable("Path", "Machine"),
             [Environment]::GetEnvironmentVariable("Path", "User"))
  $env:PATH = ($parts | Where-Object { $_ }) -join ";"
  foreach ($gitCmd in @((Join-Path $env:ProgramFiles "Git\cmd"), (Join-Path $env:LOCALAPPDATA "Programs\Git\cmd"))) {
    if ((Test-Path $gitCmd) -and ($env:PATH -notlike "*$gitCmd*")) { $env:PATH = "$env:PATH;$gitCmd" }
  }
}

# Runs one outside program and waits for that process only, at most $Minutes.
# Why not `tool | Out-Null` or Start-Process -Wait: both also wait for helpers the tool leaves
# behind holding the output pipe, and one such helper once hung the whole setup. Why a time
# limit: an installer asking a question nobody can see would never come back.
# With -Quiet the output goes to temp files (winget redraws its progress bar thousands of times).
# Returns the exit code; -1 when the program could not start, -2 when the time ran out.
# install.ps1 has the same function.
function Invoke-Capped {
  param([string]$File, [string]$Arguments, [int]$Minutes = 20, [switch]$Quiet)
  $launch = @{ FilePath = $File; ArgumentList = $Arguments; NoNewWindow = $true; PassThru = $true }
  $scratch = @()
  if ($Quiet) {
    $scratch = @([IO.Path]::GetTempFileName(), [IO.Path]::GetTempFileName())
    $launch.RedirectStandardOutput = $scratch[0]
    $launch.RedirectStandardError = $scratch[1]
  }
  $result = -1
  try {
    $p = Start-Process @launch
    $null = $p.Handle   # PS 5.1 fills ExitCode only when the handle was read before the exit
    if (-not $p.WaitForExit($Minutes * 60000)) {
      & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null
      Warn "Da dung buoc nay vi chay qua $Minutes phut: $File"
      $result = -2
    } else {
      $result = $p.ExitCode
    }
  } catch {
    Warn "Khong mo duoc $File ($($_.Exception.Message))"
  }
  $scratch | ForEach-Object { Remove-Item $_ -Force -ErrorAction SilentlyContinue }
  return $result
}

# Ends the run: closes the transcript, says what happened, and (outside the wizard) waits
# so a person can read the screen.
function Finish($code) {
  if ($LogFile) { try { Stop-Transcript | Out-Null } catch { } }
  Line ""
  if ($code -eq 0) {
    Ok "Xong. Lan sau mo Naota bang bieu tuong NAOTA tren Desktop hoac trong Start menu."
    if (-not $NoPause) { Start-Sleep -Seconds 3 }
  } else {
    Err "Cai dat chua xong. Xem cac dong mau do phia tren de biet con thieu gi."
    if ($LogFile) { Line "    Nhat ky: $LogFile" }
    Line "    Sua xong thi chay lai Naota-Setup.exe, buoc nao xong roi se duoc bo qua."
    if (-not $NoPause) { Read-Host "Bam Enter de dong cua so nay" | Out-Null }
  }
  exit $code
}

function Install-GitFromGitHub {
  # No winget (older Windows 10 without App Installer): take the newest official 64-bit
  # installer and run it silently for this user only, so no admin rights are needed.
  try {
    Line "    Dang tai Git for Windows (chung 65 MB)..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/git-for-windows/git/releases/latest" -UseBasicParsing -TimeoutSec 60
    $asset = $release.assets | Where-Object { $_.name -match "^Git-[0-9.]+-64-bit\.exe$" } | Select-Object -First 1
    if (-not $asset) { return }
    $setupExe = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $setupExe -UseBasicParsing
    Line "    Dang cai Git..."
    Invoke-Capped -File $setupExe -Arguments "/VERYSILENT /NORESTART /NOCANCEL /SP- /SUPPRESSMSGBOXES /CURRENTUSER" | Out-Null
    Refresh-Path
  } catch {
    Warn "Tai Git khong duoc: $($_.Exception.Message)"
  }
}

function Install-GitStep {
  Step "A" "Kiem tra Git (nut Cap nhat trong app can no)"
  Refresh-Path
  if (-not (Have "git") -and (Have "winget")) {
    Line "    Chua co Git, dang cai qua winget (1-3 phut)..."
    Line "    Windows hoi quyen thi bam Yes."
    Invoke-Capped -File (Get-Command winget).Source -Quiet -Arguments "install -e --id Git.Git --source winget --accept-source-agreements --accept-package-agreements" | Out-Null
    Refresh-Path
  }
  if (-not (Have "git")) { Install-GitFromGitHub }
  if (-not (Have "git")) {
    Err "Van chua co Git. Cai Git tu https://git-scm.com/download/win roi chay lai Naota-Setup.exe."
    Finish 1
  }
  Ok ((git --version) 2>&1)
}

function Get-NaotaStep {
  Step "B" "Tai Naota ve may"
  if (Test-Path (Join-Path $Dir ".git")) {
    # Running Setup again (to repair, or after a failed step) keeps the clone as it is: the
    # brain is inside, and updates come through the Update button.
    Ok "Da co ban Naota o $Dir, giu nguyen (cap nhat bang nut Cap nhat trong app)"
    return
  }
  if ((Test-Path $Dir) -and (Get-ChildItem -Force $Dir | Select-Object -First 1)) {
    Err "Thu muc $Dir da co file, nhung khong phai ban Naota tai bang git."
    Line "    Doi ten thu muc do hoac chuyen no di cho khac, roi chay lai Naota-Setup.exe."
    Finish 1
  }
  # blob:none takes every commit but downloads file contents only when needed. The updater
  # merges and rolls back on that history, which a --depth clone can refuse.
  Line "    Dang tai ma nguon Naota (1-2 phut)..."
  git clone --filter=blob:none --branch $Branch $Repo $Dir
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $Dir "install.ps1"))) {
    Err "Tai Naota tu $Repo khong duoc (xem lai mang Internet)."
    Finish 1
  }
  Ok "Da tai ve $Dir"
}

Line ""
Line " =========================================="
Line "  NAOTA - kiem tra may va cai phan con thieu"
Line "  Thu muc cai: $Dir"
Line " =========================================="

Install-GitStep
Get-NaotaStep

# ---------------------------------------------------------------- [C] install
Step "C" "Cai Python, Node, cac bo nao AI va thu vien (vai phut, lan dau lau hon)"
# Through Invoke-Capped, not `& powershell ... | Out-Host`: a pipeline waits until the last
# helper the installer left running lets go of it. Invoke-Capped waits for the installer
# alone, and its lines still reach the wizard because the child shares this output.
$inst = Join-Path $Dir "install.ps1"
$instArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$inst`" -NoStart"
if ($SkipCli) { $instArgs += " -SkipCli" }
$instCode = Invoke-Capped -File (Join-Path $PSHOME "powershell.exe") -Arguments $instArgs -Minutes 120
if ($instCode -ne 0) {
  Err "Buoc cai dat bao loi (ma $instCode)."
  Finish 1
}
Finish 0
