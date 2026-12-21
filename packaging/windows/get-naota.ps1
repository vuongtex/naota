# ============================================================
# get-naota.ps1: one-line NAOTA install for Windows, no red SmartScreen page.
#
#   irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
#
# It downloads the Naota-Setup.exe the website links to and starts its wizard.
# SmartScreen ("Windows protected your PC") only looks at files a BROWSER saved: those carry
# a "downloaded from the Internet" mark, and the .exe is not code-signed yet. A download made
# by PowerShell itself gets no such mark, which is also how Claude Code, Antigravity and Grok
# install. When the .exe gets signed (desktop-installers.yml, WINDOWS_CERT_*), the browser
# download stops warning too, and this script remains a shortcut.
#
# The body is wrapped in & { } so the person's PowerShell session keeps none of its settings.
# ASCII only: Windows PowerShell 5.1 reads text without a BOM in the ANSI code page.
# ============================================================
& {
  $ErrorActionPreference = "Stop"
  $ProgressPreference = "SilentlyContinue"   # the PS 5.1 progress bar makes downloads about ten times slower
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $out = Join-Path $env:TEMP "Naota-Setup.exe"
  $from = "https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe"

  Write-Host ""
  Write-Host "  NAOTA: dang tai bo cai dat... (downloading the installer)" -ForegroundColor Cyan
  try {
    Invoke-WebRequest -Uri $from -OutFile $out -UseBasicParsing
  } catch {
    Write-Host "  Tai bo cai dat khong duoc: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "  Xem lai mang Internet roi chay lai lenh nay." -ForegroundColor Red
    return
  }

  Write-Host "  Tai xong, dang mo trinh cai dat NAOTA... (opening the setup wizard)" -ForegroundColor Green
  Start-Process -FilePath $out
  # Everything from here on, progress too, shows in the NAOTA Setup window. Saying so keeps
  # people from watching this console and deciding the install is stuck.
  Write-Host "  Phan con lai hien trong cua so NAOTA Setup. Cua so nay dong duoc roi." -ForegroundColor Cyan
  Write-Host "  (The rest happens in the NAOTA Setup window. You can close this one.)" -ForegroundColor Cyan
}
