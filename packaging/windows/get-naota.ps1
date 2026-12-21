# ============================================================
# NAOTA - install on Windows with one line, without the red SmartScreen page
#
#   irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
#
# Fetches the same Naota-Setup.exe the website offers and opens its wizard.
# Why "Windows protected your PC" does not appear: SmartScreen inspects files a BROWSER saved
# (those carry a "came from the Internet" mark), and the .exe has no code signature yet. A file
# PowerShell downloads on its own gets no mark. Claude Code, Antigravity and Grok install the
# same way. Once the .exe is signed (desktop-installers.yml, WINDOWS_CERT_*), the normal
# download stops warning as well, and this script stays as a shortcut.
#
# All of it runs inside & { } so nothing is left behind in the person's PowerShell session.
# Plain ASCII only: Windows PowerShell 5.1 reads text with no BOM in the ANSI code page.
# ============================================================
& {
  $ErrorActionPreference = "Stop"
  $ProgressPreference = "SilentlyContinue"   # PS 5.1 draws a progress bar that slows downloads about ten times
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $url = "https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe"
  $out = Join-Path $env:TEMP "Naota-Setup.exe"
  Write-Host ""
  Write-Host "  NAOTA: dang tai bo cai... (downloading the installer)" -ForegroundColor Cyan
  try {
    Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing
  } catch {
    Write-Host "  Khong tai duoc bo cai: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "  Kiem tra mang Internet roi chay lai lenh." -ForegroundColor Red
    return
  }
  Write-Host "  Da tai xong, dang mo trinh cai dat NAOTA... (opening the setup wizard)" -ForegroundColor Green
  Start-Process -FilePath $out
  # From here on everything, progress included, happens in the NAOTA Setup window. Say so, or
  # people keep staring at this console and think the install has hung.
  Write-Host "  Moi thu tiep theo hien trong cua so NAOTA Setup. Co the dong cua so nay." -ForegroundColor Cyan
  Write-Host "  (Everything else shows in the NAOTA Setup window. You can close this one.)" -ForegroundColor Cyan
}
