# stop-naota.ps1: tat server NAOTA. Goi qua stop-naota.bat.
#
# Nhan dien server theo dong lenh "server\main.py", khong theo duong dan file exe: python.exe
# trong .venv chi la lop mo dau, no chay Python goc thanh mot tien trinh CON, va chinh tien
# trinh con do giu cong. Loc theo exe cua venv se bo sot no.
# Sau do tat them ai con giu cong 7777 (Naota chay bang python khac, hoac ban cai khac).

$stoppedAny = $false

$servers = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like '*server\main.py*' }
foreach ($proc in $servers) {
  Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
  Write-Host "  - Da tat python PID $($proc.ProcessId)"
  $stoppedAny = $true
}

$listeners = Get-NetTCPConnection -LocalPort 7777 -State Listen -ErrorAction SilentlyContinue
foreach ($conn in $listeners) {
  Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
  Write-Host "  - Da tat PID $($conn.OwningProcess) (dang giu cong 7777)"
  $stoppedAny = $true
}

if (-not $stoppedAny) { Write-Host '  (Khong co server nao dang chay)' }

# De lai dau "co y tat" cho naota-watchdog.ps1, de no khong bat lai. start-naota.vbs xoa dau nay
# ngay sau buoc tat cua chinh no, nen bat lai bang start-naota.vbs khong lam watchdog im luon.
$markerDir = if ($env:NAOTA_STATE_DIR) { $env:NAOTA_STATE_DIR } else { Join-Path $PSScriptRoot "server" }
try {
  Set-Content -LiteralPath (Join-Path $markerDir "stopped-on-purpose") -Value (Get-Date -Format s) -Encoding ASCII -ErrorAction Stop
} catch { }
exit 0
