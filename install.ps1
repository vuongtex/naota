# ============================================================
# install.ps1: set up NAOTA on Windows in one go.
#
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-NoStart] [-NoAutostart] [-SkipCli]
#
# What it does, in the order the person sees it:
#   [1] find (or install) a Python that can really run Naota: 64-bit x86, 3.10+, GIL on
#   [2] build .venv and install requirements.txt into it
#   [3] Node.js, then the four CLI brains that use a plan the person already pays for
#       (claude and codex come from npm, agy and grok from their vendors' own scripts)
#   [4] a .env made from env.example if there is none yet
#   [5] free port 7777
#   then a summary of the brains, start with Windows plus the watchdog, and [6] the server.
#
# Windows used to need four separate routes for this: setup.bat only knew claude and codex,
# and agy and grok meant pasting each vendor's command into PowerShell. People who did not
# know how ended up on the Models page with two cards saying "not installed".
#
# Two traps this file is built around:
#   - a pip failure nobody sees. The server would start and then die for want of
#     claude-agent-sdk, so step [2] stops right there and says pip failed.
#   - a CLI that is installed but not on the PATH of this session, so the summary would call
#     it missing. Refresh-Path rebuilds PATH from the registry after every install.
# Naota reads PATH once, when it starts. A CLI added while it runs needs a restart
# (stop-naota.bat, then start-naota.vbs).
#
# Nothing here may wait for a key press. Naota-Setup.exe runs this file with no console and
# copies its output into the Setup window, so every outside program (winget, npm, pip, vendor
# scripts) goes through Invoke-Capped, which waits for that one process up to a time limit.
#
# ASCII only, no Vietnamese accents: Windows PowerShell reads a .ps1 without a BOM in the ANSI
# code page, and accented letters would come out garbled.
# ============================================================
param([switch]$NoStart, [switch]$NoAutostart, [switch]$SkipCli)
# -NoStart      finish the setup but leave the server off
# -NoAutostart  do not make Naota start with Windows (it does by default)
# -SkipCli      Python side only, do not touch the four CLIs

$ErrorActionPreference = 'Continue'
# Windows PowerShell 5.1 draws a progress bar that slows Invoke-WebRequest about tenfold; on a
# PC without winget the Python and Node downloads below looked frozen.
$ProgressPreference = "SilentlyContinue"
$Root = $PSScriptRoot
Set-Location -LiteralPath $Root

# The Windows PowerShell that runs the helper scripts and the vendor scripts. In Windows
# PowerShell 5.1 it sits in $PSHOME, as before. Run from PowerShell 7 (pwsh), $PSHOME is pwsh's
# own folder with no powershell.exe in it, so the Windows folder comes next, then PATH, then
# pwsh itself.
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
$PsExe = Find-PowerShellExe

# ---------------------------------------------------------------- screen output
# Naota-Setup.exe watches for lines starting with "[n]" and "[LOI]": keep those prefixes.
function Paint([string]$Text, [string]$Color) {
  $look = @{}
  if ($Color) { $look.ForegroundColor = $Color }
  Write-Host $Text @look
}
function Say([string]$Text) { Paint $Text }
function Step($n, $t) { Paint ''; Paint "[$n] $t" Cyan }
function Ok($t) { Paint "    OK  $t" Green }
function Warn($t) { Paint "    [!] $t" Yellow }
function Err($t) { Paint "    [LOI] $t" Red }
function Fail([string]$Why, [string[]]$Hints) {
  Err $Why
  foreach ($hint in $Hints) { Say "    $hint" }
  exit 1
}
function Banner([string]$Title) {
  $bar = ' ' + ('=' * 42)
  foreach ($row in '', $bar, "  $Title", $bar) { Say $row }
}
function Have([string]$Name) { $null -ne (Get-Command $Name -ErrorAction SilentlyContinue) }

# ---------------------------------------------------------------- PATH
# An installer puts its folder into PATH in the registry, while this session still holds the
# old copy. So PATH is rebuilt from the Machine and User values (a fresh `npm` then works later
# in this run, and the summary tells the truth), plus the folders the vendor installers use
# when they leave PATH alone. The server looks in the same folders (antigravity_cli.py,
# grok_cli.py).
function Refresh-Path {
  $saved = foreach ($scope in 'Machine', 'User') { [Environment]::GetEnvironmentVariable('Path', $scope) }
  $env:PATH = @($saved | Where-Object { $_ }) -join ';'
  @(
    @($env:USERPROFILE, '.local\bin'),
    @($env:LOCALAPPDATA, "agy\bin"),
    @($env:LOCALAPPDATA, 'Programs\antigravity'),
    @($env:LOCALAPPDATA, 'Programs\grok'),
    @($env:USERPROFILE, ".grok\bin"),
    @($env:APPDATA, 'npm')
  ) | Where-Object { $_[0] } | ForEach-Object { Join-Path $_[0] $_[1] } | Where-Object { Test-Path -LiteralPath $_ } |
    Where-Object { -not $env:PATH.ToLower().Contains($_.ToLower()) } | ForEach-Object { $env:PATH += ";$_" }
}

# ---------------------------------------------------------------- running outside programs
# Starts one program and waits for THAT process only, for at most $Minutes.
#   Not `tool | Out-Null`, not Start-Process -Wait: both also wait for any helper the tool
#   leaves behind holding the output pipe, and one such helper once froze the whole install.
#   A time limit, because an installer asking a question nobody can see never comes back.
# The program prints straight into this console (or the Setup window), so its lines appear as
# they come and its warnings do not become red PowerShell errors. -Quiet sends the output to
# two temp files instead (winget redraws its progress bar thousands of times).
# Result: the exit code, -1 if it could not start, -2 if the time ran out.
# packaging/windows/bootstrap.ps1 has its own copy, since it runs before this repo is cloned.
function Invoke-Capped {
  param([string]$File, [string]$Arguments, [int]$Minutes = 20, [switch]$Quiet)
  $sinks = if ($Quiet) { 1, 2 | ForEach-Object { New-SpillFile } }
  $spec = @{ FilePath = $File; ArgumentList = $Arguments; NoNewWindow = $true; PassThru = $true }
  if ($sinks) { $spec.RedirectStandardOutput, $spec.RedirectStandardError = $sinks }
  $code = Wait-Capped $spec $File $Minutes
  $sinks | Where-Object { $_ } | ForEach-Object { Remove-Item -LiteralPath $_ -Force -ErrorAction SilentlyContinue }
  $code
}

# The waiting half of Invoke-Capped. -1 when the program would not start; when the time runs
# out the process is killed with everything it started, and the answer is -2.
function Wait-Capped($spec, $File, $Minutes) {
  # PS 5.1 only fills ExitCode if the handle was read before the program exits.
  try { $p = Start-InFolder $spec; $null = $p.Handle; $done = $p.WaitForExit($Minutes * 60000) }
  catch { Warn "Khong mo duoc $File ($($_.Exception.Message))"; return -1 }
  if ($done) { return $p.ExitCode }
  & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null
  Warn "Da dung buoc nay vi chay qua $Minutes phut: $File"
  -2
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

# Start-Process with brackets in the folder name. Windows PowerShell 5.1 reads -WorkingDirectory,
# and without one the current folder, as a wildcard pattern, so a folder such as C:\Users\a[1]\Naota
# fails with "Unable to find the specified file". Such a folder is handed over escaped; should a
# PowerShell take it literally instead, the plain name is tried once more. Any other folder
# starts exactly as before.
function Start-InFolder([hashtable]$Spec) {
  $dir = if ($Spec.WorkingDirectory) { $Spec.WorkingDirectory } else { (Get-Location).ProviderPath }
  $escaped = [Management.Automation.WildcardPattern]::Escape($dir)
  if ($escaped -eq $dir) { return Start-Process @Spec }
  $how = $Spec.Clone()
  $how.WorkingDirectory = $escaped
  try { Start-Process @how -ErrorAction Stop } catch { $how.WorkingDirectory = $dir; Start-Process @how }
}

function Winget-Install($id, $extra, [string]$What) {
  Say "    Chua co $What, dang cai qua winget (1-3 phut)..."
  Say "    Windows hoi quyen thi bam Yes."
  # --source winget leaves the Microsoft Store source out: on a PC where the Store was never
  # opened it fails or asks for its terms first.
  $line = "install -e --id $id --source winget --accept-source-agreements --accept-package-agreements $extra".TrimEnd()
  $null = Invoke-Capped -File (Get-Command winget).Source -Arguments $line -Quiet
  Refresh-Path
}

# Download one installer into %TEMP% and run it. $Locate answers the URL and the file name to
# save as (no name: nothing to do); $Run gets the saved path. A failure only warns, the caller
# checks again afterwards whether the tool is there.
function Install-FromWeb([string]$Label, [string]$Fetching, [string]$Installing, [scriptblock]$Locate, [scriptblock]$Run) {
  try {
    Say "    $Fetching"
    $url, $leaf = & $Locate
    if (-not $leaf) { return }
    $saved = Join-Path $env:TEMP $leaf
    $null = Invoke-WebRequest -Uri $url -OutFile $saved -UseBasicParsing
    Say "    $Installing"
    $null = & $Run $saved
    Refresh-Path
  } catch {
    Warn "Tai $Label khong duoc: $($_.Exception.Message)"
  }
}

# ---------------------------------------------------------------- [1] Python
# A fresh Windows 10/11 already answers to `python`: the Microsoft Store alias in
# %LOCALAPPDATA%\Microsoft\WindowsApps, which opens the Store instead of running anything.
# Believing that name made `python -m venv` fail a moment later, so every candidate is RUN
# with the probe below before it is used.
#
# The probe also insists on a 64-bit x86 build with the GIL. cryptography now publishes
# Windows wheels for x64 only (its last 32-bit wheel was 48.0.1, its last ARM64 wheel 46.0.3).
# On a 32-bit or ARM64 Python pip fetches the newest release as source, building that needs
# Rust and OpenSSL, and step [2] died with "Failed building wheel for cryptography". Windows on
# ARM runs x64 Python under emulation, so such a PC simply gets its own Python 3.12 x64.
$script:PyExe, $script:PyArgs, $script:PyWrongArch = $null, @(), $null
$PyProbe = "import sys, sysconfig; ok = sys.version_info[:2] >= (3, 10) and sysconfig.get_platform() == 'win-amd64' and not sysconfig.get_config_var('Py_GIL_DISABLED'); sys.exit(0 if ok else 1)"

function Test-Py($exe, $pre) {
  try { $null = & $exe @pre -c $PyProbe 2>$null } catch { return $false }
  $fits = $LASTEXITCODE -eq 0
  if (-not $fits) { try { Save-WrongBuild $exe $pre } catch { } }
  $fits
}

# A Python that is new enough but built for the wrong machine is remembered (the first one
# only), so the warning in step [1] can say why a second Python gets installed.
function Save-WrongBuild($exe, $pre) {
  $tag = & $exe @pre -c "import sys, sysconfig; print(sysconfig.get_platform() if sys.version_info[:2] >= (3, 10) else '')" 2>$null | Select-Object -First 1
  if (-not $script:PyWrongArch -and $tag) { $script:PyWrongArch = "$tag" }
}

# Take $exe (with launcher flags $pre) when it exists and passes the probe.
function Use-Python($exe, $pre) {
  if (-not (Have $exe)) { return $false }
  if (-not (Test-Py $exe $pre)) { return $false }
  $script:PyExe, $script:PyArgs = $exe, $pre
  return $true
}

# The py launcher with a few versions first, then plain python, then the two folders the
# python.org installer uses.
# Each candidate is a pair (program, launcher flags); Select-Object -First 1 stops the search at
# the first one that passes, so later candidates are not even run.
function Find-Python {
  $launcher = '-3.12', '-3.12-64', '-3.11', '-3' | ForEach-Object { , @('py', @($_)) }
  $plain = 'python', (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'), (Join-Path $env:ProgramFiles 'Python312\python.exe')
  $pairs = @($launcher) + @($plain | ForEach-Object { , @($_, @()) })
  $hit = $pairs | Where-Object { Use-Python $_[0] $_[1] } | Select-Object -First 1
  $null -ne $hit
}

# No winget (an older Windows 10 without App Installer) or winget failed: the official
# per-user installer needs no admin rights and puts python on the user PATH.
function Install-PythonFromOrg {
  Install-FromWeb 'Python' 'Dang tai Python 3.12 tu python.org (chung 27 MB)...' 'Dang cai Python...' {
    'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe', 'python-3.12-amd64.exe'
  } {
    param($setupExe)
    Invoke-Capped -File $setupExe -Arguments '/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1'
  }
}

function Install-ViaWinget {
  if ($script:PyWrongArch) { Warn "Python dang co tren may la ban $($script:PyWrongArch), con thu vien cua Naota can ban 64-bit (win-amd64). Se cai rieng Python 3.12 64-bit cho Naota, ban dang co van giu." }
  if (Have 'winget') { Winget-Install "Python.Python.3.12" "--scope user --architecture x64" 'Python 64-bit' }
}

# Each remedy runs only when the search before it still finds nothing; the last one gives up.
function Install-PythonStep {
  Step 1 "Kiem tra Python"
  @(
    { Install-ViaWinget },
    { Install-PythonFromOrg },
    { Fail "Van chua co Python. Tai Python 3.12 o python.org, tick 'Add python.exe to PATH' roi chay lai file nay." }
  ) | ForEach-Object { if (-not (Find-Python)) { & $_ } }
  Ok (& $script:PyExe @script:PyArgs --version 2>&1)
}

# ---------------------------------------------------------------- [2] venv + libraries
function Install-LibrariesStep {
  Step 2 "Cai thu vien Python (venv)"
  # A .venv made earlier by a 32-bit or ARM64 Python breaks on the same wheel at every run, and
  # Setup keeps saying "run me again". Drop it and build a new one on the Python from [1]
  # (install.sh does the same for a .venv on a Python that is too old).
  $oldVpy = $script:Vpy = Join-Path $Root '.venv\Scripts\python.exe'
  $sound = (Test-Path -LiteralPath $oldVpy) -and (Test-Py $oldVpy @())
  if ((Test-Path '.venv') -and -not $sound) {
    Warn '.venv cu dung mot Python khong hop (32-bit, ARM hoac hong), dang dung lai tu dau.'
    Remove-Item -Recurse -Force ".venv" -ErrorAction SilentlyContinue
  }
  if (-not (Test-Path '.venv')) {
    & $script:PyExe @script:PyArgs -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fail 'Tao .venv khong duoc' }
  }
  if (-not (Test-Path -LiteralPath $script:Vpy)) { Fail 'Khong thay .venv\Scripts\python.exe - xoa thu muc .venv roi chay lai.' }

  Say '    Dang tai va cai thu vien, day la buoc lau nhat (2-5 phut)...'
  $null = Invoke-Capped -File $script:Vpy -Arguments '-m pip install --upgrade pip -q --disable-pip-version-check' -Minutes 15
  # --prefer-binary: if the newest release of a package has no wheel for this PC, take the
  # newest one that has, instead of compiling (a normal PC has no compiler).
  $code = Invoke-Capped -File $script:Vpy -Arguments '-m pip install -r requirements.txt --prefer-binary --disable-pip-version-check' -Minutes 60
  if ($code -eq 0) { Ok 'Thu vien da cai xong (co claude-agent-sdk)'; return }
  Fail "pip install THAT BAI. Bo qua buoc nay thi server se bao 'thieu claude-agent-sdk'." @(
    'Chay lai bang tay: .venv\Scripts\python.exe -m pip install -r requirements.txt --prefer-binary',
    "Thay 'Failed building wheel': mot thu vien chua co ban dung san cho Python nay. Xoa thu muc .venv roi chay lai Setup.",
    'Thay UnicodeDecodeError: may thieu Visual C++ Build Tools, hoac mang dang chan pypi.'
  )
}

# ---------------------------------------------------------------- [3] Node + the 4 CLIs
# One row per brain, in the order of the summary. Npm rows install with npm; Script rows run
# the vendor's own install script (agy and grok are not on npm). Short is the summary label.
$Brains = @(
  @{ Bin = 'claude'; Title = 'Claude Code'; Short = 'Claude Code'; Npm = "@anthropic-ai/claude-code" },
  @{ Bin = 'codex'; Title = 'Codex - goi ChatGPT'; Short = 'Codex (ChatGPT)'; Npm = "@openai/codex" },
  @{ Bin = 'agy'; Title = 'Antigravity CLI (Google)'; Short = 'Antigravity CLI'; Script = 'https://antigravity.google/cli/install.ps1' },
  @{ Bin = 'grok'; Title = 'Grok Build (xAI)'; Short = 'Grok Build'; Script = 'https://x.ai/cli/install.ps1' }
)

# No winget: take the current 22 LTS MSI from nodejs.org. Its file name carries the patch
# number, so it is read from SHASUMS256.txt rather than pinned to a version that goes stale.
function Install-NodeFromOrg {
  Install-FromWeb 'Node.js' 'Dang tai Node.js 22 LTS tu nodejs.org (chung 30 MB)...' 'Dang cai Node.js (Windows hoi quyen thi bam Yes)...' {
    $dist = 'https://nodejs.org/dist/latest-v22.x/'
    $sums = (Invoke-WebRequest -Uri ($dist + 'SHASUMS256.txt') -UseBasicParsing).Content
    $msi = [regex]::Match($sums, 'node-v22\.[0-9]+\.[0-9]+-x64\.msi').Value
    ($dist + $msi), $msi
  } {
    param($msiPath)
    Invoke-Capped -File 'msiexec.exe' -Arguments "/i `"$msiPath`" /passive /norestart"
  }
}

function Confirm-Node {
  if (Have 'npm') { return }
  if (Have 'winget') { Winget-Install "OpenJS.NodeJS.LTS" "" 'Node.js' }
  if (-not (Have 'npm')) { Install-NodeFromOrg }
}

# After an install: read PATH again and report whether the command is there now.
function Confirm-Brain($b, [string]$Missing) {
  Refresh-Path
  if (Have $b.Bin) { Ok $b.Title } else { Warn $Missing }
}

function Add-NpmBrain($b) {
  $pkg = $b.Npm
  Say "    $($b.Title): dang cai (npm install -g $pkg)..."
  $null = Invoke-Capped -File $env:ComSpec -Arguments "/d /c npm install -g $pkg" -Minutes 15
  Confirm-Brain $b "$($b.Title) chua cai duoc. Cai tay: npm install -g $pkg"
}

# The vendor script runs in a CHILD PowerShell. Run in this one, the `exit` at its end would
# end this file too, and .env and the start with Windows would be skipped without a word.
# Invoke-Capped kills it, helpers included, after 10 minutes if it sits on a prompt.
function Add-ScriptBrain($b) {
  $url = $b.Script
  Say "    $($b.Title): dang chay script cai $url ..."
  try {
    $parts = '$ProgressPreference = ''SilentlyContinue''', '[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12', "irm '$url' | iex"
    # Base64, because Start-Process joins its arguments without quoting them and a -Command
    # with spaces, quotes and a pipe would arrive in pieces.
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($parts -join '; '))
    # -OutputFormat Text: otherwise a child started with -EncodedCommand answers in CLIXML,
    # which once filled the screen with "#< CLIXML" and a single 400,000 character XML line.
    $null = Invoke-Capped -File $PsExe -Arguments "-NoProfile -ExecutionPolicy Bypass -OutputFormat Text -EncodedCommand $enc" -Minutes 10
    Confirm-Brain $b "$($b.Title): script da chay nhung chua thay lenh. Mo cua so PowerShell moi roi thu: irm $url | iex"
  } catch {
    Warn "$($b.Title) chua cai duoc ($($_.Exception.Message)). Cai tay: irm $url | iex"
  }
}

function Install-BrainsStep {
  if ($SkipCli) { Step 3 "Bo qua buoc cai CLI (-SkipCli)"; return }
  Step 3 "Cai 4 bo nao CLI (dung goi thue bao dang co, khong phai mua API key)"
  Confirm-Node
  $withNpm = Have 'npm'
  if (-not $withNpm) { Warn 'Khong co Node.js nen bo qua Claude Code va Codex. Cai Node LTS o nodejs.org roi chay lai file nay.' }
  # One at a time, so a failure in one leaves the others alone.
  foreach ($b in $Brains) {
    if ($b.Npm -and -not $withNpm) { continue }
    if (Have $b.Bin) { Ok "$($b.Title): da co"; continue }
    if ($b.Npm) { Add-NpmBrain $b } else { Add-ScriptBrain $b }
  }
}

# ---------------------------------------------------------------- [4] .env
function Initialize-EnvStep {
  Step 4 "Kiem tra .env"
  if ((Test-Path '.env') -or -not (Test-Path 'env.example')) { Ok '.env da co'; return }
  Copy-Item 'env.example' '.env'
  Ok 'Da chep env.example thanh .env'
}

# ---------------------------------------------------------------- [5] port 7777
function Clear-PortStep {
  Step 5 "Giai phong port 7777"
  $owners = @(Get-NetTCPConnection -LocalPort 7777 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $_.OwningProcess })
  if ($owners.Count -eq 0) { Ok 'Port 7777 dang trong'; return }
  $owners | ForEach-Object {
    $owner = $_   # inside catch, $_ is the error
    try { Stop-Process -Id $owner -Force -ErrorAction Stop; Ok "Da tat tien trinh cu PID $owner" }
    catch { Warn "Khong tat duoc PID $owner - tu dong no roi chay lai." }
  }
}

# ---------------------------------------------------------------- summary
function Show-Brains {
  Refresh-Path
  Banner 'BO NAO SAN SANG (chon o trang Chon Models)'
  $Brains | ForEach-Object {
    $label = $_.Short.PadRight(15)
    $found = Get-Command $_.Bin -ErrorAction SilentlyContinue
    if ($found) { Paint "  [x] $label  $($found.Source)" Green } else { Paint "  [ ] $label  chua cai" Yellow }
  }
  $notes = '',
    '  Dang nhap tung bo nao NGAY TREN trang Chon Models cua dashboard, khong can go lenh.',
    '  Cai them CLI ve sau thi phai KHOI DONG LAI Naota (stop-naota.bat roi start-naota.vbs),',
    '  vi server dang chay chi biet PATH tu luc no bat.',
    ''
  $notes | ForEach-Object { Say $_ }
}

# ---------------------------------------------------------------- [5b] start at login
# On Windows (and on a Mac) Naota starts with the computer by default: sign in and it starts,
# then opens the dashboard. To turn it off: -NoAutostart, naota-autostart.bat uninstall, or the
# switch on the Settings page. The watchdog (naota-watchdog.ps1) brings back a server that died
# or hung, within about 3 minutes. Both are set up the same way, in this order; a helper whose
# file is missing is left out.
function Enable-Helper([string]$Script, [string]$Done, [string]$NotDone) {
  $path = Join-Path $Root $Script
  if (-not (Test-Path -LiteralPath $path)) { return }
  $code = Invoke-Capped -File $PsExe -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$path`" install" -Minutes 2 -Quiet
  if ($code -eq 0) { Ok $Done } else { Warn $NotDone }
}

function Install-Helpers {
  Enable-Helper 'naota-autostart.ps1' 'Tu khoi dong cung Windows: DA BAT (dang nhap may la Naota tu mo)' 'Chua bat duoc tu khoi dong. Bat sau bang: naota-autostart.bat install'
  Enable-Helper 'naota-watchdog.ps1' 'Watchdog: DA BAT (server chet hay treo thi tu bat lai)' 'Chua bat duoc watchdog. Bat sau bang: naota-watchdog.bat install'
}

# ---------------------------------------------------------------- [6] start the server
function Start-Naota {
  Step 6 "Bat Naota"
  # Hidden through start-naota.vbs when it is there (/open: wait for the server to answer,
  # then open the dashboard), else python main.py straight from server\.
  $vbs = Join-Path $Root 'start-naota.vbs'
  $launch, $said = if (Test-Path -LiteralPath $vbs) {
    @{ FilePath = 'wscript.exe'; ArgumentList = "//nologo `"$vbs`" /open"; WorkingDirectory = $Root },
    'Server chay nen, dashboard se tu mo. Nhat ky: server\naota.log'
  } else {
    @{ FilePath = $script:Vpy; ArgumentList = 'main.py'; WorkingDirectory = (Join-Path $Root 'server') },
    'Server dang chay'
  }
  $null = Start-InFolder $launch
  Ok $said
  foreach ($row in '', '  Mo: http://localhost:7777', '') { Say $row }
}

# ---------------------------------------------------------------- run
Banner 'NAOTA - cai dat tren Windows'
'Install-PythonStep', 'Install-LibrariesStep', 'Install-BrainsStep', 'Initialize-EnvStep', 'Clear-PortStep', 'Show-Brains' |
  ForEach-Object { & $_ }
if (-not $NoAutostart) { Install-Helpers }
if (-not $NoStart) { Start-Naota; return }
Say '  Cai xong. Bat server bang start-naota.vbs (chay nen) hoac setup.bat (co cua so).'
exit 0
