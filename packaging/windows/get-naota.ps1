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
  # No progress bar (in PowerShell 5.1 it slows a download about tenfold), and TLS 1.2 for GitHub.
  $ProgressPreference = 'SilentlyContinue'
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]'Tls12'
  # Prints each text as its own indented line in one colour.
  $tell = { param([string]$Colour, [string[]]$Text) foreach ($t in $Text) { Write-Host "  $t" -ForegroundColor $Colour } }
  $out = "$env:TEMP\Naota-Setup.exe"

  Write-Host
  & $tell Cyan 'NAOTA: dang tai bo cai dat... (downloading the installer)'
  # The download is the one step that may fail for an ordinary reason (no Internet). It reports
  # that and stops; anything else that goes wrong stops the block with PowerShell's own error.
  $saved = try {
    $null = Invoke-WebRequest -UseBasicParsing -OutFile $out -ErrorAction Stop -Uri 'https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe'
    $true
  } catch {
    & $tell Red "Tai bo cai dat khong duoc: $($_.Exception.Message)", 'Xem lai mang Internet roi chay lai lenh nay.'
    $false
  }
  if (-not $saved) { return }

  & $tell Green 'Tai xong, dang mo trinh cai dat NAOTA... (opening the setup wizard)'
  Start-Process -FilePath $out -ErrorAction Stop
  # From here on everything, progress included, shows in the NAOTA Setup window. Saying so keeps
  # people from watching this console and thinking the install hangs.
  & $tell Cyan 'Phan con lai hien trong cua so NAOTA Setup. Cua so nay dong duoc roi.', '(The rest happens in the NAOTA Setup window. You can close this one.)'
}
