' Hidden launcher for the watchdog. The "Naota Watchdog" scheduled task starts this file once a
' minute; it runs "naota-watchdog.ps1 check" in an invisible window (style 0) and waits for it
' (True), so no PowerShell console ever flashes up. Plain ASCII, wscript reads the ANSI code page.
Dim here, ps1
here = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
ps1 = here & "\naota-watchdog.ps1"
CreateObject("WScript.Shell").Run "powershell -NoProfile -ExecutionPolicy Bypass -File """ & ps1 & """ check", 0, True
