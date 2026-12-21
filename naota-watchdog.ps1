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

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$TaskName = "Naota Watchdog"

# Last "KEY=value" line for $Key in .env, quotes stripped; "" when there is none.
function Read-DotEnv([string]$Key) {
  $path = Join-Path $Root ".env"
  if (-not (Test-Path $path)) { return "" }
  $hit = Get-Content $path -ErrorAction SilentlyContinue |
    Where-Object { $_ -match "^\s*$Key\s*=" } | Select-Object -Last 1
  if (-not $hit) { return "" }
  return (($hit -split "=", 2)[1]).Trim().Trim('"').Trim("'")
}

# Environment first, then .env, then the built-in default.
function Get-Setting([string]$Key, [string]$Default) {
  foreach ($value in @([Environment]::GetEnvironmentVariable($Key), (Read-DotEnv $Key))) {
    if ($value) { return $value }
  }
  return $Default
}

$Port = Get-Setting "NAOTA_PORT" "7777"
$StateDir = Get-Setting "NAOTA_STATE_DIR" (Join-Path $Root "server")
$Threshold = [int](Get-Setting "NAOTA_WATCHDOG_FAILS" "3")
$FailFile = Join-Path $StateDir "watchdog-fails"
$StopMarker = Join-Path $StateDir "stopped-on-purpose"
$OffMarker = Join-Path $StateDir "watchdog-off"
$LogFile = Join-Path $StateDir "watchdog.log"
$StartVbs = Join-Path $Root "start-naota.vbs"
$RunnerVbs = Join-Path $Root "naota-watchdog.vbs"
# Tests put a harmless command here instead of a real restart.
$KickCmd = [Environment]::GetEnvironmentVariable("NAOTA_WATCHDOG_KICK_CMD")

function Initialize-StateDir {
  if (-not (Test-Path $StateDir)) { New-Item -ItemType Directory -Force -Path $StateDir | Out-Null }
}

function Write-Log([string]$Msg) {
  Initialize-StateDir
  $stamped = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Msg
  Add-Content -Path $LogFile -Value $stamped -Encoding UTF8
  Write-Host $stamped
}

# The task appends to the log forever: past about 1 MB keep only the newest 1000 lines.
function Limit-Log {
  if (-not (Test-Path $LogFile)) { return }
  if ((Get-Item $LogFile).Length -le 1000000) { return }
  $newest = Get-Content $LogFile -Tail 1000
  Set-Content -Path $LogFile -Value $newest -Encoding UTF8
}

function Get-FailCount {
  try { return [int]((Get-Content $FailFile -ErrorAction Stop | Select-Object -First 1).Trim()) } catch { return 0 }
}

function Set-FailCount([int]$N) {
  Initialize-StateDir
  Set-Content -Path $FailFile -Value $N -Encoding ASCII
}

# A red /health during an update is normal (the updater rolls back by itself), and a restart
# would only spoil the update. A state file older than 15 minutes is ignored, so a phase that
# got stuck long ago cannot keep the watchdog quiet for ever.
function Test-Updating {
  $stateFile = Join-Path $StateDir "update_state.json"
  if (-not (Test-Path $stateFile)) { return $false }
  if ((Get-Item $stateFile).LastWriteTime -lt (Get-Date).AddMinutes(-15)) { return $false }
  $text = Get-Content $stateFile -Raw -ErrorAction SilentlyContinue
  return [bool]($text -match '"phase"\s*:\s*"(preparing|pulling|installing|restarting|health_check|rolling_back)"')
}

function Test-Health {
  try {
    $reply = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 10
    return ($reply.StatusCode -eq 200)
  } catch { return $false }
}

function Restart-Naota {
  if ($KickCmd) {
    Write-Log "limit reached, running: $KickCmd"
    & cmd.exe /c $KickCmd
    return
  }
  Write-Log "limit reached, starting Naota again through start-naota.vbs"
  Start-Process -FilePath "wscript.exe" -ArgumentList @("//nologo", "`"$StartVbs`"") -WindowStyle Hidden
}

function Invoke-Check {
  Limit-Log
  if (Test-Health) {
    if ((Get-FailCount) -ne 0) { Write-Log "/health answers again" }
    Set-FailCount 0
    # Up again, so whoever stopped it has started it (maybe not through start-naota.vbs).
    if (Test-Path $StopMarker) { Remove-Item $StopMarker -Force -ErrorAction SilentlyContinue }
    return
  }
  # Stopped with stop-naota.bat: wait quietly until someone starts Naota.
  if (Test-Path $StopMarker) { Set-FailCount 0; return }
  if (Test-Updating) {
    Write-Log "update in progress (update_state.json), this check is skipped"
    Set-FailCount 0
    return
  }
  $misses = (Get-FailCount) + 1
  Set-FailCount $misses
  Write-Log "no answer from /health on port $Port ($misses/$Threshold in a row)"
  if ($misses -lt $Threshold) { return }
  Set-FailCount 0
  Restart-Naota
}

function Install-Watchdog {
  if (-not (Test-Path $RunnerVbs) -or -not (Test-Path $StartVbs)) {
    Write-Host "Cannot install: naota-watchdog.vbs or start-naota.vbs is not next to this script."
    exit 1
  }
  # //B (batch mode) keeps wscript silent if the runner disappears one day (folder deleted,
  # quarantined by an antivirus); otherwise "Can not find script file" pops up every minute.
  # server\windows_watchdog.py registers the task again whenever its arguments differ from
  # these, so the two places must stay identical.
  $act = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //nologo `"$RunnerVbs`""
  # One trigger repeats every minute from now on; the logon trigger brings it back after a reboot.
  $every = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
  $logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
  $about = "Restarts Naota when http://127.0.0.1:$Port/health stops answering."
  try {
    Register-ScheduledTask -TaskName $TaskName -Action $act -Trigger @($every, $logon) -Settings $set `
      -Description $about -Force -ErrorAction Stop | Out-Null
  } catch {
    Write-Host "Task Scheduler refused the task: $($_.Exception.Message)"
    exit 1
  }
  Set-FailCount 0
  if (Test-Path $OffMarker) { Remove-Item $OffMarker -Force -ErrorAction SilentlyContinue }
  Write-Log "installed: /health on port $Port checked every 60 seconds, $Threshold misses in a row -> start-naota.vbs"
  Write-Host "Log file: $LogFile"
}

function Show-Watchdog {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    Write-Host "Watchdog INSTALLED ($($task.State)): /health on port $Port every 60 seconds, limit $Threshold misses."
  } else {
    Write-Host "Watchdog NOT installed. To install: naota-watchdog.bat install"
  }
  if (Test-Path $StopMarker) { Write-Host "Naota was stopped on purpose (stop-naota.bat), so the watchdog is waiting." }
  Write-Host "Misses in a row so far: $(Get-FailCount)"
  if (Test-Path $LogFile) {
    Write-Host "--- newest log lines ---"
    Get-Content $LogFile -Tail 5
  }
}

switch ($Action.ToLower()) {
  "install" { Install-Watchdog }
  "uninstall" {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    # Removed by hand: the opt-out file tells server\windows_watchdog.py not to add it back.
    Initialize-StateDir
    Set-Content -Path $OffMarker -Value (Get-Date -Format s) -Encoding ASCII
    Write-Host "Watchdog deleted ($TaskName). To bring it back: naota-watchdog.bat install"
  }
  "remove" {
    # Autostart switched off in the dashboard: delete the task, but this is not an opt-out.
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  }
  "check" { Invoke-Check }
  default { Show-Watchdog }
}
