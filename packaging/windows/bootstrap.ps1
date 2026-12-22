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
  [string]$Branch = 'main',
  [string]$LogFile,
  [switch]$SkipCli,   # handed to install.ps1 (the CI smoke test leaves the third-party CLIs out)
  [switch]$NoPause    # CI and the wizard: never stop for Enter; a manual run keeps errors on screen
)

# Errors keep the default action (Continue): every step checks its own result below.
# Windows PowerShell 5.1 draws a progress bar that slows Invoke-WebRequest about tenfold; the
# 65 MB Git download used to look stuck.
$ProgressPreference = "SilentlyContinue"

# Console setup, each part allowed to fail on its own: UTF-8 without a BOM (the wizard decodes
# the lines as UTF-8 and a BOM would put a stray mark on its first line), a window title, and
# the transcript when a log file was asked for.
function Invoke-Quietly([scriptblock]$Work) { try { & $Work } catch { } }
Invoke-Quietly { [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false) }
Invoke-Quietly { $Host.UI.RawUI.WindowTitle = 'NAOTA - cai dat' }
if ($LogFile) { Invoke-Quietly { Start-Transcript -LiteralPath $LogFile -Force | Out-Null } }

# One printer for every kind of line. The wizard matches the "[A]", "[B]" and "[LOI]" marks,
# so those prefixes stay exactly as they are.
$Marks = @{ ok = @('    OK  ', 'Green'); warn = @('    [!] ', 'Yellow'); err = @('    [LOI] ', 'Red') }
function Say([string]$Kind, [string]$Text) {
  if (-not $Marks.ContainsKey($Kind)) { Write-Host $Text; return }
  $prefix, $color = $Marks[$Kind]
  Write-Host ($prefix + $Text) -ForegroundColor $color
}
function Step([string]$Mark, [string]$Title) {
  Write-Host
  Write-Host "[$Mark] $Title" -ForegroundColor Cyan
}
function Test-Tool([string]$Name) { $null -ne (Get-Command $Name -ErrorAction SilentlyContinue) }

# Rebuilds PATH from the registry (Machine, then User), then appends the two folders a per-user
# Git for Windows uses when they exist and PATH does not mention them yet.
function Update-Path {
  $fromRegistry = 'Machine', 'User' | ForEach-Object { [Environment]::GetEnvironmentVariable('Path', $_) }
  $env:PATH = @($fromRegistry | Where-Object { $_ }) -join ';'
  $gitHomes = "$env:ProgramFiles\Git\cmd", "$env:LOCALAPPDATA\Programs\Git\cmd"
  $missing = @($gitHomes | Where-Object { (Test-Path -LiteralPath $_) -and ($env:PATH -notlike "*$_*") })
  if ($missing.Count) { $env:PATH = (@($env:PATH) + $missing) -join ';' }
}

# Starts one outside program and waits for that process alone, for at most $Minutes.
# Piping into Out-Null or using Start-Process -Wait would also wait for any helper the program
# leaves holding the output pipe (one such helper once froze the whole setup), and without a
# limit an installer asking an invisible question would never return.
# -Quiet sends the output to two temp files (winget redraws its progress bar thousands of
# times). Gives back the exit code, -1 if the program did not start, -2 if time ran out.
# install.ps1 carries its own copy of this function.
function Invoke-Capped {
  param([string]$File, [string]$Arguments, [switch]$Quiet, [int]$Minutes = 20)
  $how = @{ FilePath = $File; ArgumentList = $Arguments; PassThru = $true; NoNewWindow = $true }
  $spill = @(if ($Quiet) { 1..2 | ForEach-Object { New-SpillFile } })
  if ($spill.Count) { $how.RedirectStandardOutput, $how.RedirectStandardError = $spill }
  try {
    $p = Start-InFolder $how
    $null = $p.Handle   # Windows PowerShell 5.1 only fills ExitCode if the handle was read first
    $code = if ($p.WaitForExit($Minutes * 60000)) { $p.ExitCode } else {
      & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null
      Say warn "Da dung buoc nay vi chay qua $Minutes phut: $File"
      -2
    }
  } catch {
    Say warn "Khong mo duoc $File ($($_.Exception.Message))"
    $code = -1
  } finally {
    $spill | ForEach-Object { Remove-Item -LiteralPath $_ -Force -ErrorAction SilentlyContinue }
  }
  $code
}

# A temp file for -Quiet output. Windows PowerShell 5.1 reads -RedirectStandardOutput and
# -RedirectStandardError as wildcard patterns, escaped or not, so a temp folder with brackets
# (a user name such as a[1]) makes Start-Process fail. Such a temp file is swapped for one in
# the Windows temp folder, then Public, then ProgramData. Any other temp file is used as before.
function New-SpillFile {
  $file = [IO.Path]::GetTempFileName()
  if ([Management.Automation.WildcardPattern]::Escape($file) -eq $file) { return $file }
  foreach ($dir in "$env:SystemRoot\Temp", $env:PUBLIC, $env:ProgramData) {
    if (-not $dir -or [Management.Automation.WildcardPattern]::Escape($dir) -ne $dir) { continue }
    $spot = Join-Path $dir ('naota-' + [guid]::NewGuid().ToString('N') + '.tmp')
    try { [IO.File]::WriteAllText($spot, ''); Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue; return $spot } catch { }
  }
  $file
}

# Start-Process with brackets in the current folder name. Windows PowerShell 5.1 reads
# -WorkingDirectory, and without one the current folder, as a wildcard pattern, so a folder such
# as C:\Users\a[1] fails with "Unable to find the specified file". Such a folder is handed over
# escaped; should a PowerShell take it literally instead, the plain name is tried once more.
# Any other folder starts exactly as before. install.ps1 carries the same function.
function Start-InFolder([hashtable]$Spec) {
  $dir = if ($Spec.WorkingDirectory) { $Spec.WorkingDirectory } else { (Get-Location).ProviderPath }
  $escaped = [Management.Automation.WildcardPattern]::Escape($dir)
  if ($escaped -eq $dir) { return Start-Process @Spec }
  $how = $Spec.Clone()
  $how.WorkingDirectory = $escaped
  try { Start-Process @how -ErrorAction Stop } catch { $how.WorkingDirectory = $dir; Start-Process @how }
}

# The Windows PowerShell that runs install.ps1. In Windows PowerShell 5.1 (the wizard) it sits
# in $PSHOME, as before. Run from PowerShell 7 (pwsh), $PSHOME is pwsh's own folder with no
# powershell.exe in it, so the Windows folder comes next, then PATH, then pwsh itself.
# install.ps1 carries the same function.
function Find-PowerShellExe {
  $spots = @((Join-Path $PSHOME 'powershell.exe'))
  if ($env:SystemRoot) { $spots += Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe' }
  foreach ($spot in $spots) { if (Test-Path -LiteralPath $spot -PathType Leaf) { return $spot } }
  foreach ($name in 'powershell', 'pwsh') {
    $found = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { return $found.Source }
  }
  $spots[0]
}

# The only way out: closes the transcript, prints the verdict and, unless -NoPause, gives a
# person time to read it (a short sleep on success, Enter on failure).
function Exit-Setup([int]$Code) {
  if ($LogFile) { Invoke-Quietly { Stop-Transcript | Out-Null } }
  Say plain ''
  if ($Code -eq 0) {
    Say ok "Xong. Lan sau mo Naota bang bieu tuong NAOTA tren Desktop hoac trong Start menu."
    if (-not $NoPause) { Start-Sleep -Seconds 3 }
    exit 0
  }
  Say err "Cai dat chua xong. Xem cac dong mau do phia tren de biet con thieu gi."
  if ($LogFile) { Say plain "    Nhat ky: $LogFile" }
  Say plain "    Sua xong thi chay lai Naota-Setup.exe, buoc nao xong roi se duoc bo qua."
  if (-not $NoPause) { Read-Host "Bam Enter de dong cua so nay" | Out-Null }
  exit $Code
}

# Fallback when there is no winget (an older Windows 10 without App Installer): the newest
# official 64-bit Git installer, run silently for this user only, so no admin rights.
# A failed download or install throws; the caller turns that into a warning.
function Install-GitFromGitHub {
  Say plain "    Dang tai Git for Windows (chung 65 MB)..."
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]'Tls12'
  $latest = Invoke-RestMethod -UseBasicParsing -TimeoutSec 60 -Uri 'https://api.github.com/repos/git-for-windows/git/releases/latest'
  $asset = @($latest.assets | Where-Object name -Match '^Git-[0-9.]+-64-bit\.exe$')[0]
  if ($null -eq $asset) { return }
  $installer = "$env:TEMP\$($asset.name)"
  Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile $installer
  Say plain "    Dang cai Git..."
  $null = Invoke-Capped -File $installer -Arguments '/VERYSILENT /NORESTART /NOCANCEL /SP- /SUPPRESSMSGBOXES /CURRENTUSER'
  Update-Path
}

function Install-WingetGit {
  Say plain "    Chua co Git, dang cai qua winget (1-3 phut)..."
  Say plain "    Windows hoi quyen thi bam Yes."
  $winget = (Get-Command winget).Source
  $null = Invoke-Capped -File $winget -Quiet -Arguments "install -e --id Git.Git --source winget --accept-source-agreements --accept-package-agreements"
  Update-Path
}

# [A] Each way of getting Git is tried in turn, and only while git is still missing.
function Confirm-Git {
  Step "A" "Kiem tra Git (nut Cap nhat trong app can no)"
  Update-Path
  $ways = @(
    @{ Usable = { Test-Tool winget }; Run = { Install-WingetGit } },
    @{ Usable = { $true }; Run = { try { Install-GitFromGitHub } catch { Say warn "Tai Git khong duoc: $($_.Exception.Message)" } } }
  )
  foreach ($way in $ways) {
    if (Test-Tool git) { break }
    if (& $way.Usable) { & $way.Run }
  }
  if (-not (Test-Tool git)) {
    Say err "Van chua co Git. Cai Git tu https://git-scm.com/download/win roi chay lai Naota-Setup.exe."
    Exit-Setup 1
  }
  Say ok "$(git --version 2>&1)"
}

# [B] What the target folder holds decides the step: our clone (kept as it is, because the
# brain lives inside and updates come through the Update button), someone else's files (stop,
# never clone over them), or nothing yet (clone).
function Confirm-Clone {
  Step "B" "Tai Naota ve may"
  $found = 'nothing'
  if (Test-Path -LiteralPath (Join-Path $Dir '.git')) { $found = 'clone' }
  elseif (Get-ChildItem -LiteralPath $Dir -Force -ErrorAction SilentlyContinue | Select-Object -First 1) { $found = 'files' }
  switch ($found) {
    'clone' {
      Say ok "Da co ban Naota o $Dir, giu nguyen (cap nhat bang nut Cap nhat trong app)"
      return
    }
    'files' {
      Say err "Thu muc $Dir da co file, nhung khong phai ban Naota tai bang git."
      Say plain "    Doi ten thu muc do hoac chuyen no di cho khac, roi chay lai Naota-Setup.exe."
      Exit-Setup 1
    }
  }
  # blob:none brings every commit and fetches file contents on demand. The updater merges and
  # rolls back over that history, which a --depth clone may refuse.
  Say plain "    Dang tai ma nguon Naota (1-2 phut)..."
  git clone --filter=blob:none --branch $Branch $Repo $Dir
  $cloned = ($LASTEXITCODE -eq 0) -and (Test-Path -LiteralPath (Join-Path $Dir 'install.ps1'))
  if (-not $cloned) {
    Say err "Tai Naota tu $Repo khong duoc (xem lai mang Internet)."
    Exit-Setup 1
  }
  Say ok "Da tai ve $Dir"
}

$rule = ' ' + ('=' * 42)
'', $rule, '  NAOTA - kiem tra may va cai phan con thieu', "  Thu muc cai: $Dir", $rule | ForEach-Object { Write-Host $_ }

Confirm-Git
Confirm-Clone

# [C] The installer runs through Invoke-Capped rather than `& powershell ... | Out-Host`: a
# pipe would wait for the last helper it left running, while Invoke-Capped waits for the
# installer alone. Its lines still reach the wizard, the child shares this output.
Step "C" "Cai Python, Node, cac bo nao AI va thu vien (vai phut, lan dau lau hon)"
$inst = Join-Path $Dir "install.ps1"
$instArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$inst`" -NoStart"
if ($SkipCli) { $instArgs = "$instArgs -SkipCli" }
$instCode = Invoke-Capped -File (Find-PowerShellExe) -Arguments $instArgs -Minutes 120
if ($instCode -ne 0) { Say err "Buoc cai dat bao loi (ma $instCode)." }
Exit-Setup ([int]($instCode -ne 0))
