# ============================================================
# install.ps1: set up NAOTA on Windows in one go.
#
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-NoStart] [-NoAutostart] [-SkipCli]
#
# Steps, in order:
#   [1] a usable Python (64-bit x86, 3.10 or newer, with the GIL)
#   [2] the .venv and every library in requirements.txt
#   [3] Node.js and the four CLI brains that run on a plan the person already pays for:
#       claude and codex from npm, agy and grok from their vendors' own scripts
#   [4] a .env copied from env.example when there is none
#   [5] port 7777 freed from whatever still holds it
#   then the brain summary, starting with Windows plus the watchdog, and [6] the server.
#
# Before this file, Windows needed four separate routes: setup.bat covered claude and codex
# only, and agy and grok meant typing each vendor's command in PowerShell. People who did not
# know how stopped at the Models page with two cards saying "not installed".
#
# Two mistakes this file guards against:
#   - pip failing unnoticed. The server would start and then die for want of
#     claude-agent-sdk, so step [2] stops on the spot and says that pip failed.
#   - a CLI that is installed but missing from the PATH of this session, which would make the
#     summary call it missing. Refresh-Path reads PATH back from the registry after each install.
# Naota itself reads PATH once, at start. A CLI added while it runs needs a restart
# (stop-naota.bat, then start-naota.vbs).
#
# Nothing in here may wait for a key. Naota-Setup.exe runs this file without a console and
# shows its output in the Setup window, so every outside program (winget, npm, pip, vendor
# scripts) runs through Invoke-Capped: it waits for that one process, up to a time limit.
#
# ASCII only, no Vietnamese accents: Windows PowerShell reads a BOM-less .ps1 in the ANSI
# code page, and accented letters would come out garbled.
# ============================================================
param(
  [switch]$NoStart,      # stop after setup, do not start the server
  [switch]$NoAutostart,  # do not register the start with Windows (on by default)
  [switch]$SkipCli       # Python libraries only, leave the four CLIs alone
)

$ErrorActionPreference = "Continue"
# The PS 5.1 progress bar makes Invoke-WebRequest about ten times slower; on a PC without
# winget the Python and Node downloads below seemed to hang.
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

# Output helpers. Naota-Setup.exe reads the "[n]" and "[LOI]" prefixes, keep them.
function Line($t) { Write-Host $t }
function Step($n, $t) { Write-Host ""; Write-Host "[$n] $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "    OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "    [!] $t" -ForegroundColor Yellow }
function Err($t) { Write-Host "    [LOI] $t" -ForegroundColor Red }
function Banner($t) {
  Line ""
  Line " =========================================="
  Line "  $t"
  Line " =========================================="
}
function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# An installer writes PATH into the registry, but this session keeps its old copy. Rebuild it
# from the Machine and User values, so a fresh `npm` works later in this run and the summary
# is right. Then add the folders the vendor installers use when they leave PATH alone; the
# server searches the same folders (antigravity_cli.py, grok_cli.py).
function Refresh-Path {
  $parts = @([Environment]::GetEnvironmentVariable("Path", "Machine"),
             [Environment]::GetEnvironmentVariable("Path", "User"))
  $env:PATH = ($parts | Where-Object { $_ }) -join ";"
  $extra = @(
    (Join-Path $env:USERPROFILE ".local\bin"),
    (Join-Path $env:LOCALAPPDATA "agy\bin"),
    (Join-Path $env:LOCALAPPDATA "Programs\antigravity"),
    (Join-Path $env:LOCALAPPDATA "Programs\grok"),
    (Join-Path $env:USERPROFILE ".grok\bin"),
    (Join-Path $env:APPDATA "npm")
  )
  foreach ($dir in $extra) {
    if ((Test-Path $dir) -and ($env:PATH -notlike "*$dir*")) { $env:PATH = "$env:PATH;$dir" }
  }
}

# Runs one outside program and waits for that process only, at most $Minutes.
# Why not `tool | Out-Null` or Start-Process -Wait: both also wait for helpers the tool leaves
# behind holding the output pipe, and one such helper once hung the whole install. Why a time
# limit: an installer asking a question nobody can see would never come back.
# The program writes straight to this console (or the Setup window), so lines show as they
# come and its warnings do not turn into red PowerShell errors. With -Quiet the output goes to
# temp files instead (winget redraws its progress bar thousands of times).
# Returns the exit code; -1 when the program could not start, -2 when the time ran out.
# packaging/windows/bootstrap.ps1 keeps a copy, since it runs before this repo is cloned.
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

function Winget-Install($id, $extra) {
  Line "    Windows hoi quyen thi bam Yes."
  # --source winget keeps the Microsoft Store source out: on a PC where the Store was never
  # opened it fails or wants its terms accepted.
  $wingetArgs = "install -e --id $id --source winget --accept-source-agreements --accept-package-agreements"
  if ($extra) { $wingetArgs += " $extra" }
  Invoke-Capped -File (Get-Command winget).Source -Arguments $wingetArgs -Quiet | Out-Null
  Refresh-Path
}

# ---------------------------------------------------------------- [1] Python
# A fresh Windows 10/11 already answers to `python`: the Microsoft Store alias in
# %LOCALAPPDATA%\Microsoft\WindowsApps, which opens the Store instead of running anything.
# Trusting that name made `python -m venv` fail soon after, so every candidate is RUN with
# the probe below before it is used.
#
# The probe also wants a 64-bit x86 build with the GIL. cryptography publishes Windows wheels
# for x64 only now (its last 32-bit wheel was 48.0.1, its last ARM64 wheel 46.0.3). On a 32-bit
# or ARM64 Python, pip takes the newest release as source, building it needs Rust and OpenSSL,
# and step [2] died with "Failed building wheel for cryptography". Windows on ARM runs x64
# Python under emulation, so such a PC gets a separate Python 3.12 x64.
$script:PyExe = $null
$script:PyArgs = @()
$script:PyWrongArch = $null
$PyProbe = "import sys, sysconfig; ok = sys.version_info[:2] >= (3, 10) and sysconfig.get_platform() == 'win-amd64' and not sysconfig.get_config_var('Py_GIL_DISABLED'); sys.exit(0 if ok else 1)"

function Test-Py($exe, $pre) {
  try {
    & $exe @pre -c $PyProbe 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return $true }
    # New enough but the wrong build: remember it, so the warning can say why another is installed.
    $platform = & $exe @pre -c "import sys, sysconfig; print(sysconfig.get_platform() if sys.version_info[:2] >= (3, 10) else '')" 2>$null |
      Select-Object -First 1
    if ($platform -and -not $script:PyWrongArch) { $script:PyWrongArch = "$platform" }
    return $false
  } catch { return $false }
}

function Find-Python {
  $tries = @(
    @("py", @("-3.12")),
    @("py", @("-3.12-64")),
    @("py", @("-3.11")),
    @("py", @("-3")),
    @("python", @()),
    @((Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"), @()),
    @((Join-Path $env:ProgramFiles "Python312\python.exe"), @())
  )
  foreach ($try in $tries) {
    $exe = $try[0]; $pre = $try[1]
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    if (Test-Py $exe $pre) {
      $script:PyExe = $exe
      $script:PyArgs = $pre
      return $true
    }
  }
  return $false
}

function Install-PythonFromOrg {
  # No winget (older Windows 10 without App Installer) or winget failed. The official per-user
  # installer needs no admin rights and puts python on the user PATH.
  try {
    Line "    Dang tai Python 3.12 tu python.org (chung 27 MB)..."
    $setupExe = Join-Path $env:TEMP "python-3.12-amd64.exe"
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $setupExe -UseBasicParsing
    Line "    Dang cai Python..."
    Invoke-Capped -File $setupExe -Arguments "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1" | Out-Null
    Refresh-Path
  } catch {
    Warn "Tai Python khong duoc: $($_.Exception.Message)"
  }
}

function Install-PythonStep {
  Step 1 "Kiem tra Python"
  if (-not (Find-Python)) {
    if ($script:PyWrongArch) {
      Warn "Python dang co tren may la ban $($script:PyWrongArch), con thu vien cua Naota can ban 64-bit (win-amd64). Se cai rieng Python 3.12 64-bit cho Naota, ban dang co van giu."
    }
    if (Have "winget") {
      Line "    Chua co Python 64-bit, dang cai qua winget (1-3 phut)..."
      Winget-Install "Python.Python.3.12" "--scope user --architecture x64"
    }
  }
  if (-not (Find-Python)) { Install-PythonFromOrg }
  if (-not (Find-Python)) {
    Err "Van chua co Python. Tai Python 3.12 o python.org, tick 'Add python.exe to PATH' roi chay lai file nay."
    exit 1
  }
  Ok "$(& $script:PyExe @script:PyArgs --version 2>&1)"
}

# ---------------------------------------------------------------- [2] venv + libraries
function Install-LibrariesStep {
  Step 2 "Cai thu vien Python (venv)"
  # A .venv built earlier on a 32-bit or ARM64 Python fails on the same wheel at every run, and
  # Setup keeps asking to be run again. Throw it away and build it on the Python found in [1]
  # (install.sh does the same for a .venv on a Python that is too old).
  $oldVpy = Join-Path $Root ".venv\Scripts\python.exe"
  if ((Test-Path ".venv") -and -not ((Test-Path $oldVpy) -and (Test-Py $oldVpy @()))) {
    Warn ".venv cu dung mot Python khong hop (32-bit, ARM hoac hong), dang dung lai tu dau."
    Remove-Item -Recurse -Force ".venv" -ErrorAction SilentlyContinue
  }
  if (-not (Test-Path ".venv")) {
    & $script:PyExe @script:PyArgs -m venv .venv
    if ($LASTEXITCODE -ne 0) { Err "Tao .venv khong duoc"; exit 1 }
  }
  $script:Vpy = Join-Path $Root ".venv\Scripts\python.exe"
  if (-not (Test-Path $script:Vpy)) { Err "Khong thay .venv\Scripts\python.exe - xoa thu muc .venv roi chay lai."; exit 1 }
  Line "    Dang tai va cai thu vien, day la buoc lau nhat (2-5 phut)..."
  Invoke-Capped -File $script:Vpy -Arguments "-m pip install --upgrade pip -q --disable-pip-version-check" -Minutes 15 | Out-Null
  # --prefer-binary: when a newer release of some package has no wheel for this PC, use the
  # newest one that does instead of compiling (there is no compiler on a normal PC).
  $pipExit = Invoke-Capped -File $script:Vpy -Arguments "-m pip install -r requirements.txt --prefer-binary --disable-pip-version-check" -Minutes 60
  if ($pipExit -ne 0) {
    Err "pip install THAT BAI. Bo qua buoc nay thi server se bao 'thieu claude-agent-sdk'."
    Line "    Chay lai bang tay: .venv\Scripts\python.exe -m pip install -r requirements.txt --prefer-binary"
    Line "    Thay 'Failed building wheel': mot thu vien chua co ban dung san cho Python nay. Xoa thu muc .venv roi chay lai Setup."
    Line "    Thay UnicodeDecodeError: may thieu Visual C++ Build Tools, hoac mang dang chan pypi."
    exit 1
  }
  Ok "Thu vien da cai xong (co claude-agent-sdk)"
}

# ---------------------------------------------------------------- [3] Node + the 4 CLIs
function Install-NodeFromOrg {
  # No winget: fetch the current 22 LTS MSI from nodejs.org. Its name carries the patch number,
  # so look it up in SHASUMS256.txt instead of pinning a version that goes stale.
  try {
    Line "    Dang tai Node.js 22 LTS tu nodejs.org (chung 30 MB)..."
    $dist = "https://nodejs.org/dist/latest-v22.x/"
    $sums = (Invoke-WebRequest -Uri ($dist + "SHASUMS256.txt") -UseBasicParsing).Content
    $msi = ([regex]::Match($sums, "node-v22\.[0-9]+\.[0-9]+-x64\.msi")).Value
    if (-not $msi) { return }
    $msiPath = Join-Path $env:TEMP $msi
    Invoke-WebRequest -Uri ($dist + $msi) -OutFile $msiPath -UseBasicParsing
    Line "    Dang cai Node.js (Windows hoi quyen thi bam Yes)..."
    Invoke-Capped -File "msiexec.exe" -Arguments "/i `"$msiPath`" /passive /norestart" | Out-Null
    Refresh-Path
  } catch {
    Warn "Tai Node.js khong duoc: $($_.Exception.Message)"
  }
}

function Install-NpmBrains {
  $brains = @(
    @{ pkg = "@anthropic-ai/claude-code"; bin = "claude"; ten = "Claude Code" },
    @{ pkg = "@openai/codex"; bin = "codex"; ten = "Codex - goi ChatGPT" }
  )
  foreach ($b in $brains) {
    if (Have $b.bin) { Ok "$($b.ten): da co"; continue }
    Line "    $($b.ten): dang cai (npm install -g $($b.pkg))..."
    Invoke-Capped -File $env:ComSpec -Arguments "/d /c npm install -g $($b.pkg)" -Minutes 15 | Out-Null
    Refresh-Path
    if (Have $b.bin) { Ok "$($b.ten)" } else { Warn "$($b.ten) chua cai duoc. Cai tay: npm install -g $($b.pkg)" }
  }
}

# agy and grok are not on npm: each vendor ships an install script, run one at a time so a
# failure in one leaves the other alone.
function Install-ScriptBrains {
  $brains = @(
    @{ bin = "agy"; ten = "Antigravity CLI (Google)"; url = "https://antigravity.google/cli/install.ps1" },
    @{ bin = "grok"; ten = "Grok Build (xAI)"; url = "https://x.ai/cli/install.ps1" }
  )
  foreach ($b in $brains) {
    if (Have $b.bin) { Ok "$($b.ten): da co"; continue }
    Line "    $($b.ten): dang chay script cai $($b.url) ..."
    try {
      # The vendor script runs in a CHILD PowerShell. Run here, an `exit` at its end would end
      # this file too, and the later steps (.env, start with Windows) would silently be skipped.
      # Invoke-Capped kills it and its helpers after 10 minutes if it waits on a prompt.
      $cmd = "`$ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm '$($b.url)' | iex"
      # Base64 because Start-Process joins its arguments without quoting them, and a -Command
      # string with spaces, quotes and a pipe would arrive in pieces.
      $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
      # -OutputFormat Text: with -EncodedCommand the child answers in CLIXML otherwise, which once
      # filled the screen with "#< CLIXML" and one XML line 400,000 characters long.
      Invoke-Capped -File (Join-Path $PSHOME "powershell.exe") -Arguments "-NoProfile -ExecutionPolicy Bypass -OutputFormat Text -EncodedCommand $enc" -Minutes 10 | Out-Null
      Refresh-Path
      if (Have $b.bin) { Ok "$($b.ten)" } else { Warn "$($b.ten): script da chay nhung chua thay lenh. Mo cua so PowerShell moi roi thu: irm $($b.url) | iex" }
    } catch {
      Warn "$($b.ten) chua cai duoc ($($_.Exception.Message)). Cai tay: irm $($b.url) | iex"
    }
  }
}

function Install-BrainsStep {
  if ($SkipCli) {
    Step 3 "Bo qua buoc cai CLI (-SkipCli)"
    return
  }
  Step 3 "Cai 4 bo nao CLI (dung goi thue bao dang co, khong phai mua API key)"
  if (-not (Have "npm") -and (Have "winget")) {
    Line "    Chua co Node.js, dang cai qua winget (1-3 phut)..."
    Winget-Install "OpenJS.NodeJS.LTS" ""
  }
  if (-not (Have "npm")) { Install-NodeFromOrg }
  if (Have "npm") {
    Install-NpmBrains
  } else {
    Warn "Khong co Node.js nen bo qua Claude Code va Codex. Cai Node LTS o nodejs.org roi chay lai file nay."
  }
  Install-ScriptBrains
}

# ---------------------------------------------------------------- [4] .env
function Initialize-EnvStep {
  Step 4 "Kiem tra .env"
  if ((-not (Test-Path ".env")) -and (Test-Path "env.example")) {
    Copy-Item "env.example" ".env"
    Ok "Da chep env.example thanh .env"
  } else {
    Ok ".env da co"
  }
}

# ---------------------------------------------------------------- [5] port 7777
function Clear-PortStep {
  Step 5 "Giai phong port 7777"
  $holders = Get-NetTCPConnection -LocalPort 7777 -State Listen -ErrorAction SilentlyContinue
  if (-not $holders) { Ok "Port 7777 dang trong"; return }
  foreach ($h in $holders) {
    try { Stop-Process -Id $h.OwningProcess -Force -ErrorAction Stop; Ok "Da tat tien trinh cu PID $($h.OwningProcess)" }
    catch { Warn "Khong tat duoc PID $($h.OwningProcess) - tu dong no roi chay lai." }
  }
}

# ---------------------------------------------------------------- summary
function Show-Brains {
  Refresh-Path
  Banner "BO NAO SAN SANG (chon o trang Models)"
  $rows = @(
    @("claude", "Claude Code    "),
    @("codex", "Codex (ChatGPT)"),
    @("agy", "Antigravity CLI"),
    @("grok", "Grok Build     ")
  )
  foreach ($row in $rows) {
    if (Have $row[0]) {
      Write-Host "  [x] $($row[1])  $((Get-Command $row[0]).Source)" -ForegroundColor Green
    } else {
      Write-Host "  [ ] $($row[1])  chua cai" -ForegroundColor Yellow
    }
  }
  Line ""
  Line "  Dang nhap tung bo nao NGAY TREN trang Models cua dashboard, khong can go lenh."
  Line "  Cai them CLI ve sau thi phai KHOI DONG LAI Naota (stop-naota.bat roi start-naota.vbs),"
  Line "  vi server dang chay chi biet PATH tu luc no bat."
  Line ""
}

# ---------------------------------------------------------------- [5b] start at login
# Installing on Windows (or a Mac) also makes Naota start with the computer by default: sign in
# and it starts, then opens the dashboard. Off: -NoAutostart, naota-autostart.bat uninstall, or
# the switch on the Settings page. The watchdog (naota-watchdog.ps1) restarts a server that died
# or hung within about 3 minutes. Both are installed the same way, in this order, and a helper
# whose file is missing is skipped.
function Install-Helpers {
  $helpers = @(
    @("naota-autostart.ps1", "Tu khoi dong cung Windows: DA BAT (dang nhap may la Naota tu mo)", "Chua bat duoc tu khoi dong. Bat sau bang: naota-autostart.bat install"),
    @("naota-watchdog.ps1", "Watchdog: DA BAT (server chet hay treo thi tu bat lai)", "Chua bat duoc watchdog. Bat sau bang: naota-watchdog.bat install")
  )
  foreach ($h in $helpers) {
    $helperFile = Join-Path $Root $h[0]
    if (-not (Test-Path $helperFile)) { continue }
    $code = Invoke-Capped -File (Join-Path $PSHOME "powershell.exe") -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$helperFile`" install" -Minutes 2 -Quiet
    if ($code -eq 0) { Ok $h[1] } else { Warn $h[2] }
  }
}

# ---------------------------------------------------------------- [6] start the server
function Start-Naota {
  Step 6 "Bat Naota"
  $vbs = Join-Path $Root "start-naota.vbs"
  if (Test-Path $vbs) {
    # /open: wait for the server, then open the dashboard.
    Start-Process "wscript.exe" -ArgumentList "//nologo `"$vbs`" /open" -WorkingDirectory $Root
    Ok "Server chay nen, dashboard se tu mo. Nhat ky: server\naota.log"
  } else {
    Start-Process $script:Vpy -ArgumentList "main.py" -WorkingDirectory (Join-Path $Root "server")
    Ok "Server dang chay"
  }
  Line ""
  Line "  Mo: http://localhost:7777"
  Line ""
}

# ---------------------------------------------------------------- run
Line ""
Line " =========================================="
Line "  NAOTA - cai dat tren Windows"
Line " =========================================="
Install-PythonStep
Install-LibrariesStep
Install-BrainsStep
Initialize-EnvStep
Clear-PortStep
Show-Brains
if (-not $NoAutostart) { Install-Helpers }
if ($NoStart) {
  Line "  Cai xong. Bat server bang start-naota.vbs (chay nen) hoac setup.bat (co cua so)."
  exit 0
}
Start-Naota
