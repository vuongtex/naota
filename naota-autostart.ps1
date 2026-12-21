# ============================================================
# naota-autostart.ps1: bat hoac tat viec NAOTA tu chay khi dang nhap Windows.
# Ban Windows cua bin/naota-autostart.sh. Thuong goi qua naota-autostart.bat:
#
#   naota-autostart.bat install     ghi muc tu chay (install.ps1 goi buoc nay mac dinh)
#   naota-autostart.bat uninstall   xoa muc tu chay
#   naota-autostart.bat status      cho biet dang bat hay tat (mac dinh)
#
# Muc tu chay la gia tri "Naota" trong HKCU\...\CurrentVersion\Run, dung cho ma nut bat tat
# trong dashboard dung, nen khong can quyen admin. Gia tri do chay start-naota.vbs /open: server
# len nen roi dashboard tu mo trong cua so rieng.
# Shortcut NAOTA.lnk trong thu muc Startup la cach cu: de ca hai thi luc dang nhap co hai ban
# Naota tranh nhau cong 7777, nen install va uninstall deu xoa no.
# ============================================================
param([string]$Action = "status")

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$Approved = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
$Name = "Naota"   # cung ten voi _AUTOSTART_NAME phia server
$Lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "NAOTA.lnk"   # chi con de don

function Remove-OldShortcut {
  if (Test-Path $Lnk) { Remove-Item $Lnk -Force }
}

# Task Manager tat mot muc tu chay bang cach dat bit 1 o byte dau cua gia tri cung ten trong
# StartupApproved. Bat lai o day thi go bit do, giong nut trong dashboard.
function Clear-TaskManagerBlock {
  try {
    $flag = (Get-ItemProperty -Path $Approved -Name $Name -ErrorAction Stop).$Name
    if ($flag -and ($flag[0] -band 1)) {
      Set-ItemProperty -Path $Approved -Name $Name -Value ([byte[]](2,0,0,0,0,0,0,0,0,0,0,0))
    }
  } catch { }
}

function Install-Autostart {
  $vbs = Join-Path $Root "start-naota.vbs"
  if (-not (Test-Path $vbs)) {
    Write-Host "Khong thay start-naota.vbs ben canh file nay. Dat naota-autostart.ps1 o thu muc goc cua Naota."
    exit 1
  }
  # Phai trung tung ky tu voi lenh dashboard ghi, khong thi dashboard bao "duong dan cu".
  $cmd = "wscript.exe //nologo `"$vbs`" /open"
  if (-not (Test-Path $RunKey)) { New-Item -Path $RunKey -Force | Out-Null }
  Set-ItemProperty -Path $RunKey -Name $Name -Value $cmd
  Clear-TaskManagerBlock
  Remove-OldShortcut
  Write-Host "Da bat tu khoi dong: moi lan dang nhap Windows, Naota tu chay va mo dashboard."
  Write-Host "Muon tat: naota-autostart.bat uninstall, hoac nut o trang Cai dat cua dashboard."
}

function Uninstall-Autostart {
  Remove-ItemProperty -Path $RunKey -Name $Name -ErrorAction SilentlyContinue
  Remove-OldShortcut
  Write-Host "Da tat tu khoi dong cung Windows."
}

function Show-Autostart {
  $current = (Get-ItemProperty -Path $RunKey -Name $Name -ErrorAction SilentlyContinue).$Name
  if ($current) {
    Write-Host "Tu khoi dong DANG BAT: $current"
  } elseif (Test-Path $Lnk) {
    Write-Host "Dang bat theo cach cu (shortcut $Lnk). Chay naota-autostart.bat install de chuyen sang cach moi."
  } else {
    Write-Host "Tu khoi dong CHUA BAT. Bat bang: naota-autostart.bat install"
  }
}

switch ($Action.ToLower()) {
  "install" { Install-Autostart }
  "uninstall" { Uninstall-Autostart }
  default { Show-Autostart }
}
