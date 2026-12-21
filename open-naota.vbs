' ----------------------------------------------------------------------------
' open-naota.vbs: what the NAOTA icons on the Desktop and in the Start menu run.
'
' If the server already answers /health, this only opens the app window. If it does not,
' start-naota.vbs /open starts it hidden, waits for it and opens the window itself.
'
' The icons must not point at start-naota.vbs directly: that script stops the running
' server before starting a new one, so a second click on the icon would throw away every
' background job. NAOTA.bat follows the same rule, but shows a console window; this does not.
'
' Plain ASCII: wscript reads the file in the ANSI code page.
' ----------------------------------------------------------------------------
Option Explicit
Dim fso, sh, root, port, url
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)

port = sh.ExpandEnvironmentStrings("%NAOTA_PORT%")
If port = "" Or port = "%NAOTA_PORT%" Then port = "7777"
url = "http://127.0.0.1:" & port

If ServerUp() Then
  OpenWindow
Else
  sh.Run "wscript.exe //nologo """ & root & "\start-naota.vbs"" /open", 0, False
End If

' True only for a 200 from /health; any error (refused, timeout) means not up.
Function ServerUp()
  Dim http
  ServerUp = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
  http.setTimeouts 2000, 2000, 2000, 2000
  http.Open "GET", url & "/health", False
  http.Send
  If Err.Number = 0 Then ServerUp = (http.Status = 200)
  Err.Clear
  On Error GoTo 0
End Function

' An app window has no address bar and its own taskbar button. Edge comes with every
' Windows 10 and 11, Chrome is the second choice, the default browser the last.
Sub OpenWindow()
  Dim exe
  For Each exe In Array( _
      sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%") & "\Microsoft\Edge\Application\msedge.exe", _
      sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Microsoft\Edge\Application\msedge.exe", _
      sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Google\Chrome\Application\chrome.exe", _
      sh.ExpandEnvironmentStrings("%LocalAppData%") & "\Google\Chrome\Application\chrome.exe")
    If fso.FileExists(exe) Then
      sh.Run """" & exe & """ --app=" & url, 1, False
      Exit Sub
    End If
  Next
  sh.Run url, 1, False
End Sub
