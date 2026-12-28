' ----------------------------------------------------------------------------
' start-naota.vbs: runs the NAOTA server in the background with no console window.
'
'   wscript start-naota.vbs          start the server only (the Update button and
'                                    start-naota.bat call it like this)
'   wscript start-naota.vbs /open    start it, wait until /health answers, then open the
'                                    dashboard (used at sign-in and right after install)
'   wscript start-naota.vbs /show    as /open, but a server that answers is left running and
'                                    only its window is opened (used by open-naota.vbs)
'
' Steps, in order: stop the copy that is running (stop-naota.bat), undo an update that a
' power cut left half way (only when there is one), drop the
' "stopped on purpose" marker, keep the last five logs, launch server\main.py, and only
' then, with /open, open the dashboard.
' Server log: server\naota.log. To stop it: stop-naota.bat.
'
' ASCII only: wscript reads this file in the machine's ANSI code page.
' ----------------------------------------------------------------------------
Option Explicit
Const LOG_COPIES = 5
Dim fso, sh, root
Set fso = WScript.CreateObject("Scripting.FileSystemObject")
Set sh = WScript.CreateObject("WScript.Shell")
root = fso.GetFile(WScript.ScriptFullName).ParentFolder.Path

Main

Sub Main()
  Dim marker, mode
  If WScript.Arguments.Count > 0 Then mode = LCase(WScript.Arguments(0))

  ' Already running: only show it. Stopping it here would kill every background job.
  If mode = "/show" Then
    If Answered(DashboardUrl() & "/health") Then
      ShowAppWindow DashboardUrl()
      Exit Sub
    End If
  End If

  ' Wait for the stop step (True) and keep what it printed in server\stop-last.log. It is
  ' called by its full path: with NoDefaultCurrentDirectoryInExePath set, cmd will not find
  ' a bare name in the current folder.
  InstallDirCmd "call " & Quoted(fso.BuildPath(root, "stop-naota.bat")) & " > server\stop-last.log 2>&1", True

  ' An updater of 1.186.0 or before leaves no such folder: this makes one, if there is need.
  KeepRepairTool
  If fso.FileExists(fso.BuildPath(root, ".venv\naota_boot_repair.py")) Then
    InstallDirCmd ".venv\Scripts\python.exe .venv\naota_boot_repair.py >> server\stop-last.log 2>&1", True
  End If

  ' A power cut during an update leaves this folder: finish going back to the old release
  ' before starting. Exits at once when the updater itself is the one calling us.
  If fso.FileExists(fso.BuildPath(root, ".naota-update\updater.py")) Then
    InstallDirCmd ".venv\Scripts\python.exe .naota-update\updater.py --resume >> server\stop-last.log 2>&1", True
  End If

  ' stop-naota.bat has just left the marker that tells the watchdog to stay away. This is a
  ' START, so the marker has to go, or the watchdog would never restart the server again.
  marker = fso.BuildPath(root, "server\stopped-on-purpose")
  If fso.FileExists(marker) Then
    fso.DeleteFile marker, True
  End If

  RotateLogs fso.BuildPath(root, "server\naota")

  ' Do not wait (False): the server keeps running and this script carries on.
  InstallDirCmd ".venv\Scripts\python.exe server\main.py > server\naota.log 2>&1", False

  If mode = "/open" Or mode = "/show" Then MoDashboard
End Sub

' Going back to a release that does not have boot_repair.py, git deletes it first of all, so it
' is run from a copy in .venv, which git never touches.
Sub KeepRepairTool()
  On Error Resume Next
  fso.CopyFile fso.BuildPath(root, "server\boot_repair.py"), fso.BuildPath(root, ".venv\naota_boot_repair.py"), True
  Err.Clear
  On Error GoTo 0
End Sub

' Every command first changes into the install folder: the caller's working folder is not
' to be trusted (it once made the stop step fail with "stop-naota.bat is not recognized").
' The cmd window stays hidden (0).
Sub InstallDirCmd(tail, untilDone)
  Dim full
  full = "cmd /c cd /d " & Quoted(root) & " && " & tail
  sh.Run full, 0, untilDone
End Sub

Function Quoted(text)
  Quoted = Chr(34) & text & Chr(34)
End Function

Function Numbered(base, n)
  Numbered = base & "-" & n & ".log"
End Function

' The start command overwrites naota.log, so the previous one is moved aside first:
' naota-1.log is the newest, at most LOG_COPIES are kept. A file that cannot be moved
' (still open, for instance) is simply skipped.
Sub RotateLogs(base)
  Dim n
  If Not fso.FileExists(base & ".log") Then Exit Sub
  On Error Resume Next
  If fso.FileExists(Numbered(base, LOG_COPIES)) Then fso.DeleteFile Numbered(base, LOG_COPIES), True
  For n = LOG_COPIES - 1 To 1 Step -1
    If fso.FileExists(Numbered(base, n)) Then fso.MoveFile Numbered(base, n), Numbered(base, n + 1)
  Next
  fso.MoveFile base & ".log", Numbered(base, 1)
  Err.Clear
  On Error GoTo 0
End Sub

' Asks /health once a second, 60 times at most, then opens the dashboard whether
' or not the server came up in time.
Sub MoDashboard()
  Dim url, i
  url = DashboardUrl()
  For i = 1 To 60
    WScript.Sleep 1000
    If Answered(url & "/health") Then Exit For
  Next
  ShowAppWindow url
End Sub

Function DashboardUrl()
  DashboardUrl = "http://127.0.0.1:" & PortSetting("%NAOTA_PORT%", "7777")
End Function

' The variable token comes back unchanged when it is not set.
Function PortSetting(token, fallback)
  Dim value
  value = sh.ExpandEnvironmentStrings(token)
  If value = token Or Len(value) = 0 Then value = fallback
  PortSetting = value
End Function

' True only for a 200; a refused connection or a timeout is an error and counts as no.
Function Answered(target)
  Dim req
  Answered = False
  On Error Resume Next
  Set req = CreateObject("WinHttp.WinHttpRequest.5.1")
  ' 1 = HTTPREQUEST_PROXYSETTING_DIRECT: 127.0.0.1 never goes through a proxy. Without it a
  ' machine-wide WinHTTP proxy (netsh winhttp set proxy) would get this request and the
  ' local server would never count as up.
  req.SetProxy 1
  req.SetTimeouts 2000, 2000, 2000, 2000
  req.Open "GET", target, False
  req.Send
  If Err.Number = 0 Then Answered = (req.Status = 200)
  Err.Clear
  On Error GoTo 0
End Function

' The first browser found, Edge before Chrome, or "" when neither is installed.
Function BrowserExe()
  Dim spot, candidate
  BrowserExe = ""
  For Each spot In Array("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", _
                         "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe", _
                         "%ProgramFiles%\Google\Chrome\Application\chrome.exe", _
                         "%LocalAppData%\Google\Chrome\Application\chrome.exe")
    candidate = sh.ExpandEnvironmentStrings(spot)
    If fso.FileExists(candidate) Then
      BrowserExe = candidate
      Exit Function
    End If
  Next
End Function

' An app-style window (--app=, no address bar) like NAOTA.bat opens; with no Edge and no
' Chrome the default browser gets the plain address.
Sub ShowAppWindow(url)
  Dim exe
  exe = BrowserExe()
  If Len(exe) = 0 Then
    sh.Run url, 1, False
  Else
    sh.Run Quoted(exe) & " --app=" & url, 1, False
  End If
End Sub
