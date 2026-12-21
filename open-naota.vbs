' ----------------------------------------------------------------------------
' open-naota.vbs: the target of the NAOTA icons on the Desktop and in the Start menu.
'
' A server that already answers /health only gets its app window opened. Otherwise
' start-naota.vbs /open is run hidden: it starts the server, waits and opens the window.
'
' Why the icons never run start-naota.vbs themselves: that script stops the running
' server first, so clicking the icon a second time would kill every background job.
' NAOTA.bat keeps to the same rule with a console window; this script shows none.
'
' ASCII only: wscript reads this file in the ANSI code page.
' ----------------------------------------------------------------------------
Option Explicit
Dim fso, sh, root, url, http
Set fso = WScript.CreateObject("Scripting.FileSystemObject")
Set sh = WScript.CreateObject("WScript.Shell")
root = fso.GetFile(WScript.ScriptFullName).ParentFolder.Path
url = "http://127.0.0.1:" & ChosenPort()

If ServerUp() Then
  OpenWindow
Else
  sh.Run "wscript.exe //nologo """ & root & "\start-naota.vbs"" /open", 0, False
End If

' NAOTA_PORT when it is set and not empty, 7777 otherwise.
Function ChosenPort()
  ChosenPort = sh.Environment("PROCESS").Item("NAOTA_PORT")
  If Len(ChosenPort) = 0 Then ChosenPort = "7777"
End Function

' Up means a 200 from /health. Refused, timed out or anything else means down.
Function ServerUp()
  Dim answered
  Set http = Reply(url & "/health")
  answered = Not (http Is Nothing)
  If answered Then answered = (http.Status = 200)
  ServerUp = answered
End Function

' The finished request, or Nothing when it could not be sent at all. The error trap is
' local to this function and ends with it.
Function Reply(target)
  Dim req
  Set Reply = Nothing
  On Error Resume Next
  Set req = CreateObject("WinHttp.WinHttpRequest.5.1")
  ' 1 = HTTPREQUEST_PROXYSETTING_DIRECT: 127.0.0.1 never goes through a proxy. Without it a
  ' machine-wide WinHTTP proxy (netsh winhttp set proxy) would get this request and the
  ' local server would never count as up.
  req.SetProxy 1
  req.SetTimeouts 2000, 2000, 2000, 2000
  req.Open "GET", target, False
  req.Send
  If Err.Number = 0 Then Set Reply = req
End Function

' Where Edge and Chrome install themselves; the first one present wins, "" for none.
Function FirstBrowser()
  Dim spot
  FirstBrowser = ""
  For Each spot In Array("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", _
                         "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe", _
                         "%ProgramFiles%\Google\Chrome\Application\chrome.exe", _
                         "%LocalAppData%\Google\Chrome\Application\chrome.exe")
    If fso.FileExists(sh.ExpandEnvironmentStrings(spot)) Then
      FirstBrowser = sh.ExpandEnvironmentStrings(spot)
      Exit Function
    End If
  Next
End Function

' An app window has no address bar and a taskbar button of its own. Every Windows 10 and
' 11 ships Edge, Chrome comes second, and the default browser is the last resort.
Sub OpenWindow()
  Dim exe
  exe = FirstBrowser()
  If Len(exe) > 0 Then
    sh.Run Chr(34) & exe & Chr(34) & " --app=" & url, 1, False
  Else
    sh.Run url, 1, False
  End If
End Sub
