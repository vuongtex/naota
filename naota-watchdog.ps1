# ============================================================================
# naota-watchdog.ps1: restarts NAOTA on Windows when it stops answering.
# The Windows counterpart of watchdog.sh. People run it through naota-watchdog.bat; the
# scheduled task runs it through naota-watchdog.vbs, so no window shows.
#
#   naota-watchdog.bat install     create the per-user task "Naota Watchdog" (no admin rights)
#   naota-watchdog.bat uninstall   delete the task and keep it deleted (the server stops re-adding it)
#   naota-watchdog.bat check       a single health check; this is what the task runs every minute
#   naota-watchdog.bat status      task state, the current miss count and the newest log lines
#   (remove)                       delete the task without opting out; the dashboard uses this
#                                  when autostart is switched off
#
# Background: the server once died without a traceback or a crash event, and nothing on
# Windows started it again, because the "Naota" Run key only fires at logon. Now /health is
# asked once a minute. After NAOTA_WATCHDOG_FAILS misses in a row (3 by default) the watchdog
# runs start-naota.vbs, which clears away whatever is left of the old server and starts a new one.
#
# The watchdog does nothing while:
#   - Naota was stopped on purpose: stop-naota.bat leaves server\stopped-on-purpose behind.
#     start-naota.vbs deletes it, and so does a check that finds /health green again;
#   - an update runs: server\update_state.json shows an active phase and is under 15 minutes old.
#
# Settings come from the environment, else from .env beside this file: NAOTA_PORT (7777),
# NAOTA_STATE_DIR (.\server), NAOTA_WATCHDOG_FAILS (3).
# ASCII only: Windows PowerShell 5.1 reads a script that has no BOM in the ANSI code page.
# ============================================================================
param([string]$Action = "status")

# The task name travels as a splat, so every scheduler call names the same task.
$Task = @{ TaskName = "Naota Watchdog" }
$StartVbs, $RunnerVbs = "start-naota.vbs", "naota-watchdog.vbs" | ForEach-Object { Join-Path $PSScriptRoot $_ }

# .env beside the script, read once into KEY -> value (a later line for a key wins, quotes dropped).
$DotEnv = @{}
Get-Content -LiteralPath (Join-Path $PSScriptRoot ".env") -ErrorAction SilentlyContinue | ForEach-Object {
  if ($_ -match '^\s*([^=]*?)\s*=(.*)$') { $DotEnv[$matches[1]] = $matches[2].Trim().Trim('"').Trim("'") }
}

# Built-in values, each replaced by the first non-empty of: process environment, .env.
$Cfg = @{ NAOTA_PORT = "7777"; NAOTA_STATE_DIR = Join-Path $PSScriptRoot "server"; NAOTA_WATCHDOG_FAILS = "3" }
foreach ($key in @($Cfg.Keys)) {
  foreach ($given in [Environment]::GetEnvironmentVariable($key), $DotEnv[$key]) { if ($given) { $Cfg[$key] = $given; break } }
}
$Port, $StateDir = $Cfg.NAOTA_PORT, $Cfg.NAOTA_STATE_DIR
$Threshold = [int]$Cfg.NAOTA_WATCHDOG_FAILS
$HealthUrl = "http://127.0.0.1:$Port/health"
$FailFile, $StopMarker, $LogFile = "watchdog-fails", "stopped-on-purpose", "watchdog.log" |
  ForEach-Object { Join-Path $StateDir $_ }
$OffMarker = Join-Path $StateDir "watchdog-off"
# Tests put a harmless command here instead of a real restart.
$KickCmd = [Environment]::GetEnvironmentVariable("NAOTA_WATCHDOG_KICK_CMD")

# New-Item -Force hands back a folder that is already there, so this is safe to repeat.
function Use-StateDir { $null = New-Item -ItemType Directory -Force -Path $StateDir }
function Save-Count([int]$N) { Use-StateDir; Set-Content -LiteralPath $FailFile -Value $N -Encoding ASCII }
function Get-FailCount { try { [int]("$(Get-Content -LiteralPath $FailFile -TotalCount 1 -ErrorAction Stop)".Trim()) } catch { 0 } }
function Stop-WithMessage([string]$Text) { Write-Host $Text; exit 1 }

# Appends one stamped line to the log and echoes the same line on screen.
function Write-Log([string]$Msg) {
  Use-StateDir
  Add-Content -LiteralPath $LogFile -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $Msg" -Encoding UTF8 -PassThru | Write-Host
}

function Test-Health {
  $ask = @{ Uri = $HealthUrl; UseBasicParsing = $true; TimeoutSec = 10 }
  try { (Invoke-WebRequest @ask).StatusCode -eq 200 } catch { $false }
}

# A red /health during an update is normal (the updater rolls back by itself) and a restart
# would spoil it. A state file older than 15 minutes no longer counts, so a phase stuck long
# ago cannot keep the watchdog quiet for ever.
function Test-Updating {
  $state = Get-Item -LiteralPath (Join-Path $StateDir "update_state.json") -ErrorAction SilentlyContinue
  if (-not $state -or $state.LastWriteTime -lt (Get-Date).AddMinutes(-15)) { return $false }
  $busy = '"phase"\s*:\s*"(preparing|pulling|installing|restarting|health_check|rolling_back)"'
  [bool]((Get-Content -LiteralPath $state.FullName -Raw -ErrorAction SilentlyContinue) -match $busy)
}

function Invoke-Check {
  # The task appends forever: past about 1 MB keep only the newest 1000 lines.
  if ((Get-Item -LiteralPath $LogFile -ErrorAction SilentlyContinue).Length -gt 1000000) {
    Set-Content -LiteralPath $LogFile -Value (Get-Content -LiteralPath $LogFile -Tail 1000) -Encoding UTF8
  }
  $misses = Get-FailCount
  if (Test-Health) {
    if ($misses) { Write-Log "/health answers again" }
    Save-Count 0
    # Up again, so whoever stopped it has started it (maybe not through start-naota.vbs).
    if (Test-Path -LiteralPath $StopMarker) { Remove-Item -LiteralPath $StopMarker -Force -ErrorAction SilentlyContinue }
  } elseif (Test-Path -LiteralPath $StopMarker) {
    Save-Count 0   # stopped with stop-naota.bat: wait quietly until someone starts Naota
  } elseif (Test-Updating) {
    Write-Log "update in progress (update_state.json), this check is skipped"
    Save-Count 0
  } else {
    $misses += 1
    Write-Log "no answer from /health on port $Port ($misses/$Threshold in a row)"
    $reached = $misses -ge $Threshold
    Save-Count $(if ($reached) { 0 } else { $misses })
    if ($reached) { Restart-Naota }
  }
}

function Restart-Naota {
  if ($KickCmd) { Write-Log "limit reached, running: $KickCmd"; & cmd.exe /c $KickCmd; return }
  Write-Log "limit reached, starting Naota again through start-naota.vbs"
  Start-Process -FilePath "wscript.exe" -ArgumentList @("//nologo", "`"$StartVbs`"") -WindowStyle Hidden
}

function Install-Watchdog {
  if (-not ((Test-Path -LiteralPath $RunnerVbs) -and (Test-Path -LiteralPath $StartVbs))) {
    Stop-WithMessage "Cannot install: naota-watchdog.vbs or start-naota.vbs is not next to this script."
  }
  # //B (batch mode) keeps wscript silent if the runner disappears one day (folder deleted,
  # quarantined by an antivirus); otherwise "Can not find script file" pops up every minute.
  # server\windows_watchdog.py registers the task again whenever its arguments differ from
  # these, so the two places must stay identical.
  $rules = @{
    AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true; StartWhenAvailable = $true
    MultipleInstances = "IgnoreNew"; ExecutionTimeLimit = New-TimeSpan -Minutes 5
  }
  $job = @{
    Action      = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //nologo `"$RunnerVbs`""
    # Repeat each minute from now on, and come back at logon after a reboot.
    Trigger     = @(
      (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)),
      (New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"))
    Settings    = New-ScheduledTaskSettingsSet @rules
    Description = "Restarts Naota when $HealthUrl stops answering."
  }
  try { $null = Register-ScheduledTask @Task @job -Force -ErrorAction Stop }
  catch { Stop-WithMessage "Task Scheduler refused the task: $($_.Exception.Message)" }
  Save-Count 0
  if (Test-Path -LiteralPath $OffMarker) { Remove-Item -LiteralPath $OffMarker -Force -ErrorAction SilentlyContinue }
  Write-Log "installed: /health on port $Port checked every 60 seconds, $Threshold misses in a row -> start-naota.vbs"
  Write-Host "Log file: $LogFile"
}

function Show-Watchdog {
  $found = Get-ScheduledTask @Task -ErrorAction SilentlyContinue
  $lines = @("Watchdog NOT installed. To install: naota-watchdog.bat install")
  if ($found) { $lines = @("Watchdog INSTALLED ($($found.State)): /health on port $Port every 60 seconds, limit $Threshold misses.") }
  if (Test-Path -LiteralPath $StopMarker) { $lines += "Naota was stopped on purpose (stop-naota.bat), so the watchdog is waiting." }
  $lines += "Misses in a row so far: $(Get-FailCount)"
  $lines | ForEach-Object { Write-Host $_ }
  if (-not (Test-Path -LiteralPath $LogFile)) { return }
  Write-Host "--- newest log lines ---"
  Get-Content -LiteralPath $LogFile -Tail 5
}

# Takes the task away. Only the manual uninstall leaves the opt-out file that tells
# server\windows_watchdog.py not to add it back; "remove" (autostart off) does not.
function Remove-Watchdog([switch]$OptOut) {
  Unregister-ScheduledTask @Task -Confirm:$false -ErrorAction SilentlyContinue
  if (-not $OptOut) { return }
  Use-StateDir
  Set-Content -LiteralPath $OffMarker -Value (Get-Date -Format s) -Encoding ASCII
  Write-Host "Watchdog deleted ($($Task.TaskName)). To bring it back: naota-watchdog.bat install"
}

switch ($Action) {
  "install" { Install-Watchdog }
  "uninstall" { Remove-Watchdog -OptOut }
  "remove" { Remove-Watchdog }
  "check" { Invoke-Check }
  default { Show-Watchdog }
}
