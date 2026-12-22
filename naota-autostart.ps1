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

$Name = "Naota"   # cung ten voi _AUTOSTART_NAME phia server
$WinCurrent = "HKCU:\Software\Microsoft\Windows\CurrentVersion"
$RunKey = "$WinCurrent\Run"
$Approved = "$WinCurrent\Explorer\StartupApproved\Run"
$Lnk = [IO.Path]::Combine([Environment]::GetFolderPath("Startup"), "NAOTA.lnk")   # chi con de don
# Muc "Naota" trong Run key, dung chung cho doc va ghi.
$Entry = @{ Path = $RunKey; Name = $Name }

# Cach cu: shortcut trong Startup. Con thi bo, de khong chay hai ban.
function Clear-LegacyShortcut { if (Test-Path -LiteralPath $Lnk) { Remove-Item -LiteralPath $Lnk -Force } }

# Task Manager danh dau "tat" bang bit 1 cua byte dau trong StartupApproved\Run (cung ten muc).
# Muc dang bi danh dau thi ghi lai 12 byte "bat", giong nut trong dashboard. Loi o day bo qua.
function Undo-TaskManagerOff {
  $mark = @{ Path = $Approved; Name = $Name }
  try {
    $bits = (Get-ItemProperty @mark -ErrorAction Stop).$Name
    if ($bits -and ($bits[0] -band 1)) { Set-ItemProperty @mark -Value ([byte[]](@(2) + @(0) * 11)) }
  } catch { }
}

$Steps = @{
  install = {
    # Join-Path chu khong ghep "$PSScriptRoot\...": cai o goc o dia thi thu muc da co "\" o cuoi,
    # ghep tay ra "\\" va lenh khong con trung tung ky tu voi lenh dashboard ghi.
    $vbs = Join-Path $PSScriptRoot "start-naota.vbs"
    if (-not (Test-Path -LiteralPath $vbs)) { Write-Host "Khong thay start-naota.vbs ben canh file nay. Dat naota-autostart.ps1 o thu muc goc cua Naota."; exit 1 }
    # Dashboard so tung ky tu voi chuoi nay; lech la no bao "duong dan cu".
    $cmd = "wscript.exe //nologo `"$vbs`" /open"
    if (-not (Test-Path $RunKey)) { $null = New-Item -Path $RunKey -Force }
    Set-ItemProperty @Entry -Value $cmd
    Undo-TaskManagerOff
    Clear-LegacyShortcut
    "Da bat tu khoi dong: moi lan dang nhap Windows, Naota tu chay va mo dashboard.",
    "Muon tat: naota-autostart.bat uninstall, hoac nut o trang Cai dat cua dashboard." | ForEach-Object { Write-Host $_ }
  }
  uninstall = {
    Remove-ItemProperty -Path $RunKey -Name $Name -ErrorAction SilentlyContinue
    Clear-LegacyShortcut
    Write-Host "Da tat tu khoi dong cung Windows."
  }
  status = {
    $current = (Get-ItemProperty @Entry -ErrorAction SilentlyContinue).$Name
    $said = "Tu khoi dong CHUA BAT. Bat bang: naota-autostart.bat install"
    if ($current) { $said = "Tu khoi dong DANG BAT: $current" }
    elseif (Test-Path -LiteralPath $Lnk) { $said = "Dang bat theo cach cu (shortcut $Lnk). Chay naota-autostart.bat install de chuyen sang cach moi." }
    Write-Host $said
  }
}

# Hashtable khong phan biet hoa thuong; viec la thi coi nhu status.
$step = $Steps["$Action"]
if (-not $step) { $step = $Steps.status }
& $step
