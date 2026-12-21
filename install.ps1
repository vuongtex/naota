# ============================================================
# NAOTA - one-time setup on Windows
#
#   powershell -ExecutionPolicy Bypass -File install.ps1
#
# One pass does it all: the Python libraries (in a venv), the FOUR CLI brains that run on a
# subscription the person already pays for (claude, codex, agy, grok), the .env file, freeing
# port 7777, and then starting the server.
#
# Why this file exists: Windows users used to need four separate routes. setup.bat only set up
# claude and codex, and agy and grok meant opening PowerShell and typing each vendor's command
# by hand. Anyone not at home with that stopped at the Models page, facing two cards that said
# the CLI was not installed.
#
# Two traps, both handled below:
#   1. A failed `pip install` that nobody checks. The server then starts and dies later because
#      claude-agent-sdk is missing. Step [2] stops right there and says pip failed.
#   2. A CLI that was just installed but is not on THIS session's PATH yet, so the summary calls
#      it missing. Refresh-Path reads PATH again from the registry after every install.
#
# IMPORTANT: Naota reads PATH once, when it starts. A CLI added while the server runs only shows
# up after Naota is restarted (stop-naota.bat, then start-naota.vbs).
#
# NOTHING here may wait for a key press. Naota-Setup.exe runs this file HIDDEN (no console
# window) and shows its lines inside the Setup screen. Every outside program (winget, npm, pip,
# the vendor install scripts) goes through Invoke-Capped, which waits for that one process and
# gives up after a time limit.
#
# Keep this file plain ASCII, no Vietnamese accents: Windows PowerShell reads a .ps1 without a
# BOM in the ANSI code page, and accented letters would turn to garbage on the user's screen.
# ============================================================
param(
  [switch]$NoStart,      # finish without starting the server
  [switch]$NoAutostart,  # do not start with Windows (it does by default)
  [switch]$SkipCli       # skip the 4 CLIs, set up the Python libraries only
)

$ErrorActionPreference = "Continue"
# Windows PowerShell 5.1 draws a progress bar that slows Invoke-WebRequest about ten times, so
# on PCs without winget the Python and Node downloads below looked frozen.
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Line($t) { Write-Host $t }
function Step($n, $t) { Write-Host "" ; Write-Host "[$n] $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "    OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "    [!] $t" -ForegroundColor Yellow }
function Err($t) { Write-Host "    [LOI] $t" -ForegroundColor Red }

# A running session does NOT pick up PATH changes an installer writes to the registry. Read the
# Machine and User values again, so the summary tells the truth and an `npm` that winget just
# installed can be used later in this same run.
function Refresh-Path {
  $m = [Environment]::GetEnvironmentVariable("Path", "Machine")
  $u = [Environment]::GetEnvironmentVariable("Path", "User")
  $env:PATH = (@($m, $u) | Where-Object { $_ }) -join ";"
  # The vendor installers put agy and grok in these folders when they do not write PATH (or
  # have not yet). The server looks in the same places (antigravity_cli.py, grok_cli.py), so
  # the summary must not report a CLI as missing when Naota will find it anyway.
  foreach ($d in @((Join-Path $env:USERPROFILE ".local\bin"),
                   (Join-Path $env:LOCALAPPDATA "agy\bin"),
                   (Join-Path $env:LOCALAPPDATA "Programs\antigravity"),
                   (Join-Path $env:LOCALAPPDATA "Programs\grok"),
                   (Join-Path $env:USERPROFILE ".grok\bin"),
                   (Join-Path $env:APPDATA "npm"))) {
    if ((Test-Path $d) -and ($env:PATH -notlike "*$d*")) { $env:PATH = "$env:PATH;$d" }
  }
}

function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# Starts one outside program and waits for that process alone, for at most $Minutes.
#   - `tool | Out-Null` and `-Wait` would also wait for any helper the tool leaves running
#     (it keeps the output pipe open), and one such helper once froze the whole install.
#   - With no limit, an installer stuck on a question no one can see would never return.
#   - The program prints straight to the screen (or the Setup window), so its lines appear as
#     they happen and its warnings do not come out as red PowerShell errors.
# -Quiet sends the output to temp files instead: winget repaints its progress bar thousands of times.
# Gives back the exit code, -1 if the program would not start, -2 if it ran out of time.
# packaging/windows/bootstrap.ps1 carries the same function, because it runs before the clone exists.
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

function Winget-Install($id, $extra) {
  Line "    Neu Windows hien bang hoi quyen thi bam Yes."
  # --source winget: otherwise winget also queries the Microsoft Store source, which fails or
  # asks to accept its terms on a PC where the Store was never opened.
  $a = "install -e --id $id --source winget --accept-source-agreements --accept-package-agreements"
  if ($extra) { $a = "$a $extra" }
  Invoke-Capped -File (Get-Command winget).Source -Arguments $a -Quiet | Out-Null
  Refresh-Path
}

Line ""
Line " =========================================="
Line "  NAOTA - cai dat tren Windows"
Line " =========================================="

# ---------------------------------------------------------------- [1] Python
# On a fresh Windows 10/11, `python` already answers: it is the Microsoft Store alias in
# %LOCALAPPDATA%\Microsoft\WindowsApps, and it opens the Store instead of running code. The old
# `Have "python"` test believed that stub was real, and `python -m venv` failed two lines later.
# So every candidate below is RUN with a version check before it is used.
#
# The check also insists on a 64-bit x86 build with the GIL. Without it, step 4 failed with
# "Failed building wheel for cryptography": cryptography now ships Windows wheels for x64 only
# (the last 32-bit wheel was 48.0.1, the last ARM64 one 46.0.3), so on a 32-bit or ARM64 Python
# pip picks the newest release as source code, which needs Rust and OpenSSL to build, and Setup
# always stopped there. Windows on ARM runs x64 Python through emulation, so such a PC gets its
# own Python 3.12 x64 below rather than using the one it has.
$script:PyExe = $null
$script:PyArgs = @()
$script:PyWrongArch = $null
$PyProbe = "import sys, sysconfig; ok = sys.version_info[:2] >= (3, 10) and sysconfig.get_platform() == 'win-amd64' and not sysconfig.get_config_var('Py_GIL_DISABLED'); sys.exit(0 if ok else 1)"
function Test-Py($exe, $pre) {
  try {
    & $exe @pre -c $PyProbe 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return $true }
    # Note a Python that is recent enough but the wrong build, so Setup can say why it installs another.
    $plat = (& $exe @pre -c "import sys, sysconfig; print(sysconfig.get_platform() if sys.version_info[:2] >= (3, 10) else '')" 2>$null | Select-Object -First 1)
    if ($plat -and -not $script:PyWrongArch) { $script:PyWrongArch = "$plat" }
    return $false
  } catch { return $false }
}
function Find-Python {
  $cands = @(
    @{ exe = "py"; pre = @("-3.12") },
    @{ exe = "py"; pre = @("-3.12-64") },
    @{ exe = "py"; pre = @("-3.11") },
    @{ exe = "py"; pre = @("-3") },
    @{ exe = "python"; pre = @() },
    @{ exe = (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"); pre = @() },
    @{ exe = (Join-Path $env:ProgramFiles "Python312\python.exe"); pre = @() }
  )
  foreach ($c in $cands) {
    if (-not (Get-Command $c.exe -ErrorAction SilentlyContinue)) { continue }
    if (Test-Py $c.exe $c.pre) { $script:PyExe = $c.exe; $script:PyArgs = $c.pre; return $true }
  }
  return $false
}

Step 1 "Kiem tra Python"
if (-not (Find-Python)) {
  if ($script:PyWrongArch) {
    Warn "Python dang co tren may la ban $($script:PyWrongArch), thu vien cua Naota can ban 64-bit (win-amd64). Cai them Python 3.12 64-bit rieng cho Naota, ban cu de nguyen."
  }
  if (Have "winget") {
    Line "    Chua co Python 64-bit, dang cai bang winget (1-3 phut)..."
    Winget-Install "Python.Python.3.12" "--scope user --architecture x64"
  }
}
if (-not (Find-Python)) {
  # Either there is no winget (an older Windows 10 without App Installer) or it failed. The
  # official per-user installer needs no admin rights and adds python to the user PATH.
  try {
    Line "    Dang tai Python 3.12 tu python.org (khoang 27 MB)..."
    $pyInst = Join-Path $env:TEMP "python-3.12-amd64.exe"
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $pyInst -UseBasicParsing
    Line "    Dang cai Python..."
    Invoke-Capped -File $pyInst -Arguments "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1" | Out-Null
    Refresh-Path
  } catch {
    Warn "Khong tai duoc Python: $($_.Exception.Message)"
  }
}
if (-not (Find-Python)) {
  Err "Chua co Python. Tai Python 3.12 o python.org, tick 'Add python.exe to PATH', roi chay lai file nay."
  exit 1
}
$pyv = (& $script:PyExe @script:PyArgs --version 2>&1)
Ok "$pyv"

# ---------------------------------------------------------------- [2] venv + libraries
Step 2 "Cai thu vien Python (venv)"
# A .venv made earlier on a 32-bit or ARM64 Python fails on the same wheel every time, and Setup
# keeps saying "run me again". Rebuild it on the Python found above (install.sh does the same
# for a .venv built on a Python that is too old).
$oldVpy = Join-Path $Root ".venv\Scripts\python.exe"
if ((Test-Path ".venv") -and -not ((Test-Path $oldVpy) -and (Test-Py $oldVpy @()))) {
  Warn ".venv cu duoc tao bang Python khong dung duoc (32-bit, ARM hoac hong), dang tao lai."
  Remove-Item -Recurse -Force ".venv" -ErrorAction SilentlyContinue
}
if (-not (Test-Path ".venv")) {
  & $script:PyExe @script:PyArgs -m venv .venv
  if ($LASTEXITCODE -ne 0) { Err "Khong tao duoc .venv"; exit 1 }
}
$vpy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $vpy)) { Err "Thieu .venv\Scripts\python.exe - xoa thu muc .venv roi chay lai."; exit 1 }
Line "    Dang tai va cai thu vien, buoc nay lau nhat (2-5 phut)..."
Invoke-Capped -File $vpy -Arguments "-m pip install --upgrade pip -q --disable-pip-version-check" -Minutes 15 | Out-Null
# --prefer-binary: if a later release of some package drops the wheel for this machine, pip uses
# the newest release that still has one rather than compiling, which a PC with no compilers cannot do.
$pipCode = Invoke-Capped -File $vpy -Arguments "-m pip install -r requirements.txt --prefer-binary --disable-pip-version-check" -Minutes 60
if ($pipCode -ne 0) {
  Err "pip install THAT BAI. Server se bao 'thieu claude-agent-sdk' neu bo qua buoc nay."
  Line "    Thu lai: .venv\Scripts\python.exe -m pip install -r requirements.txt --prefer-binary"
  Line "    Gap 'Failed building wheel': mot thu vien khong co ban dung san cho Python nay. Xoa thu muc .venv roi chay lai Setup."
  Line "    Hay gap loi UnicodeDecodeError thi may dang thieu Visual C++ Build Tools / mang chan pypi."
  exit 1
}
Ok "Da cai xong thu vien (gom claude-agent-sdk)"

# ---------------------------------------------------------------- [3] Node + the 4 CLIs
if ($SkipCli) {
  Step 3 "Bo qua buoc cai CLI (-SkipCli)"
} else {
  Step 3 "Cai 4 bo nao CLI (chay bang goi thue bao, khong can mua API key)"
  if (-not (Have "npm")) {
    if (Have "winget") {
      Line "    Chua co Node.js, dang cai bang winget (1-3 phut)..."
      Winget-Install "OpenJS.NodeJS.LTS" ""
    }
  }
  if (-not (Have "npm")) {
    # No winget: download the current 22 LTS MSI straight from nodejs.org. Its file name includes
    # the patch number, so read it from SHASUMS256.txt rather than pinning one that goes out of date.
    try {
      Line "    Dang tai Node.js 22 LTS tu nodejs.org (khoang 30 MB)..."
      $base = "https://nodejs.org/dist/latest-v22.x/"
      $sums = (Invoke-WebRequest -Uri ($base + "SHASUMS256.txt") -UseBasicParsing).Content
      $msi = ([regex]::Match($sums, "node-v22\.[0-9]+\.[0-9]+-x64\.msi")).Value
      if ($msi) {
        $out = Join-Path $env:TEMP $msi
        Invoke-WebRequest -Uri ($base + $msi) -OutFile $out -UseBasicParsing
        Line "    Dang cai Node.js (neu Windows hoi quyen thi bam Yes)..."
        Invoke-Capped -File "msiexec.exe" -Arguments "/i `"$out`" /passive /norestart" | Out-Null
        Refresh-Path
      }
    } catch {
      Warn "Khong tai duoc Node.js: $($_.Exception.Message)"
    }
  }
  if (Have "npm") {
    foreach ($it in @(
      @{ pkg = "@anthropic-ai/claude-code"; bin = "claude"; ten = "Claude Code" },
      @{ pkg = "@openai/codex"; bin = "codex"; ten = "Codex - goi ChatGPT" }
    )) {
      if (Have $it.bin) { Ok "$($it.ten): da co san"; continue }
      Line "    $($it.ten): dang cai (npm install -g $($it.pkg))..."
      Invoke-Capped -File $env:ComSpec -Arguments "/d /c npm install -g $($it.pkg)" -Minutes 15 | Out-Null
      Refresh-Path
      if (Have $it.bin) { Ok "$($it.ten)" } else { Warn "$($it.ten) cai chua duoc. Cai tay: npm install -g $($it.pkg)" }
    }
  } else {
    Warn "Chua co Node.js nen bo qua Claude Code + Codex. Cai Node LTS o nodejs.org roi chay lai file nay."
  }

  # agy and grok are NOT npm packages; each vendor has its own install script. Each one is
  # tried on its own, so one failure does not block the others.
  foreach ($it in @(
    @{ bin = "agy"; ten = "Antigravity CLI (Google)"; url = "https://antigravity.google/cli/install.ps1" },
    @{ bin = "grok"; ten = "Grok Build (xAI)"; url = "https://x.ai/cli/install.ps1" }
  )) {
    if (Have $it.bin) { Ok "$($it.ten): da co san"; continue }
    Line "    $($it.ten): dang cai tu $($it.url) ..."
    try {
      # Run it in a CHILD PowerShell, not with Invoke-Expression here. A vendor script that ends
      # with `exit` would otherwise end THIS script as well, and the steps after it (Python
      # libraries, .env, starting at login) would quietly never happen. Invoke-Capped kills it,
      # helpers included, after 10 minutes, so a script waiting on a prompt cannot stall setup.
      $cmd = "`$ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm '$($it.url)' | iex"
      # -EncodedCommand: Start-Process glues its arguments together without quoting, so a plain
      # -Command string holding spaces, quotes and a pipe would arrive broken.
      $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
      # -OutputFormat Text: a child PowerShell given -EncodedCommand replies in CLIXML, which once
      # printed "#< CLIXML" and a single 400,000 character line of XML on screen.
      Invoke-Capped -File (Join-Path $PSHOME "powershell.exe") -Arguments "-NoProfile -ExecutionPolicy Bypass -OutputFormat Text -EncodedCommand $enc" -Minutes 10 | Out-Null
      Refresh-Path
      if (Have $it.bin) { Ok "$($it.ten)" } else { Warn "$($it.ten): script chay xong nhung chua thay binary. Mo PowerShell moi roi thu: irm $($it.url) | iex" }
    } catch {
      Warn "$($it.ten) cai chua duoc ($($_.Exception.Message)). Cai tay: irm $($it.url) | iex"
    }
  }
}

# ---------------------------------------------------------------- [4] .env
Step 4 "Kiem tra .env"
if ((-not (Test-Path ".env")) -and (Test-Path "env.example")) {
  Copy-Item "env.example" ".env"
  Ok "Da tao .env tu env.example"
} else {
  Ok ".env da co"
}

# ---------------------------------------------------------------- [5] port 7777
Step 5 "Giai phong port 7777"
$conns = Get-NetTCPConnection -LocalPort 7777 -State Listen -ErrorAction SilentlyContinue
if ($conns) {
  foreach ($c in $conns) {
    try { Stop-Process -Id $c.OwningProcess -Force -ErrorAction Stop; Ok "Da tat tien trinh cu PID $($c.OwningProcess)" }
    catch { Warn "Khong tat duoc PID $($c.OwningProcess) - dong tay roi chay lai." }
  }
} else {
  Ok "Port 7777 dang trong"
}

# ---------------------------------------------------------------- summary
Refresh-Path
Line ""
Line " =========================================="
Line "  BO NAO SAN SANG (chon o trang Models)"
Line " =========================================="
foreach ($it in @(
  @{ bin = "claude"; ten = "Claude Code    " },
  @{ bin = "codex"; ten = "Codex (ChatGPT)" },
  @{ bin = "agy"; ten = "Antigravity CLI" },
  @{ bin = "grok"; ten = "Grok Build     " }
)) {
  if (Have $it.bin) {
    $p = (Get-Command $it.bin).Source
    Write-Host "  [x] $($it.ten)  $p" -ForegroundColor Green
  } else {
    Write-Host "  [ ] $($it.ten)  chua cai" -ForegroundColor Yellow
  }
}
Line ""
Line "  Dang nhap tung bo nao NGAY TRONG trang Models cua dashboard - khong can go lenh."
Line "  Cai them CLI sau nay thi phai KHOI DONG LAI Naota (stop-naota.bat roi start-naota.vbs),"
Line "  vi tien trinh dang chay giu PATH cua luc no bat."
Line ""

# ---------------------------------------------------------------- [5b] start at login
# By default, installing Naota on Windows or a Mac also makes it start with the computer:
# signing in starts Naota, which then opens the dashboard by itself. To turn it off use
# -NoAutostart, naota-autostart.bat uninstall, or the switch on the Settings page.
# The watchdog (naota-watchdog.ps1) brings a server that died or hung back within about 3 minutes.
# Both helpers are installed the same way, in this order; a helper file that is missing is skipped.
if (-not $NoAutostart) {
  foreach ($helper in @(
    @{ file = "naota-autostart.ps1"; ok = "Tu khoi dong cung Windows: BAT (dang nhap may la Naota tu mo)"; fail = "Chua bat duoc tu khoi dong. Bat sau: naota-autostart.bat install" },
    @{ file = "naota-watchdog.ps1"; ok = "Watchdog: BAT (server chet hoac treo thi tu bat lai)"; fail = "Chua bat duoc watchdog. Bat sau: naota-watchdog.bat install" }
  )) {
    $helperPath = Join-Path $Root $helper.file
    if (-not (Test-Path $helperPath)) { continue }
    $helperCode = Invoke-Capped -File (Join-Path $PSHOME "powershell.exe") -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$helperPath`" install" -Minutes 2 -Quiet
    if ($helperCode -eq 0) { Ok $helper.ok } else { Warn $helper.fail }
  }
}

# ---------------------------------------------------------------- [6] start the server
if ($NoStart) {
  Line "  Cai xong. Bat server: start-naota.vbs (chay nen) hoac setup.bat (hien cua so)."
  exit 0
}
Step 6 "Bat Naota"
$vbs = Join-Path $Root "start-naota.vbs"
if (Test-Path $vbs) {
  # /open: wait until the server is up, then open the dashboard.
  Start-Process "wscript.exe" -ArgumentList "//nologo `"$vbs`" /open" -WorkingDirectory $Root
  Ok "Server dang chay nen, dashboard se tu mo. Log: server\naota.log"
} else {
  Start-Process $vpy -ArgumentList "main.py" -WorkingDirectory (Join-Path $Root "server")
  Ok "Server dang chay"
}
Line ""
Line "  Mo: http://localhost:7777"
Line ""
