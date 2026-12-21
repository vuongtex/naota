' ----------------------------------------------------------------------------
' start-naota.vbs: bat server NAOTA chay nen, khong hien cua so cmd nao.
'
'   wscript start-naota.vbs          chi bat server (nut Cap nhat, start-naota.bat dung kieu nay)
'   wscript start-naota.vbs /open    bat server, cho no tra loi /health roi mo dashboard
'                                    (luc dang nhap may va luc vua cai xong)
'
' Thu tu viec: tat ban dang chay bang stop-naota.bat, xoa dau "co y tat", cat lai log cu,
' chay server\main.py, sau cung moi mo dashboard neu co /open.
' Nhat ky server: server\naota.log. Tat server: stop-naota.bat.
'
' Chi dung chu ASCII: wscript doc file nay theo bang ma ANSI cua may.
' ----------------------------------------------------------------------------
Option Explicit
Dim fso, sh, root, marker
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)

' Moi lenh deu tu "cd /d" vao thu muc cai: thu muc lam viec cua noi goi khong dang tin, tung
' lam buoc tat chet im voi loi 'stop-naota.bat is not recognized'. Goi stop-naota.bat bang duong
' dan day du, vi cmd khong tim ten tran trong thu muc hien tai khi may bat
' NoDefaultCurrentDirectoryInExePath. Cho buoc nay xong (True), ghi ket qua vao stop-last.log.
RunHidden "call """ & root & "\stop-naota.bat"" > server\stop-last.log 2>&1", True

' stop-naota.bat vua de lai server\stopped-on-purpose de bao watchdog dung bat lai.
' Day la lenh BAT, nen bo dau do di, khong thi watchdog im mai.
marker = root & "\server\stopped-on-purpose"
If fso.FileExists(marker) Then fso.DeleteFile marker, True

KeepLastLogs root & "\server\naota", 5

' Khong cho (False): server chay mai, script nay di tiep.
RunHidden ".venv\Scripts\python.exe server\main.py > server\naota.log 2>&1", False

If WScript.Arguments.Count > 0 Then
  If LCase(WScript.Arguments(0)) = "/open" Then MoDashboard
End If

' Chay mot lenh cmd o thu muc cai, cua so an.
Sub RunHidden(cmdLine, waitForIt)
  sh.Run "cmd /c cd /d """ & root & """ && " & cmdLine, 0, waitForIt
End Sub

' Lenh chay server ghi de naota.log, nen doi ten ban cu truoc: naota-1.log la moi nhat,
' giu toi da keep ban. Loi nao o day (file dang mo...) cung bo qua.
Sub KeepLastLogs(base, keep)
  Dim n
  If Not fso.FileExists(base & ".log") Then Exit Sub
  On Error Resume Next
  For n = keep To 1 Step -1
    If n = keep Then
      If fso.FileExists(base & "-" & n & ".log") Then fso.DeleteFile base & "-" & n & ".log", True
    ElseIf fso.FileExists(base & "-" & n & ".log") Then
      fso.MoveFile base & "-" & n & ".log", base & "-" & (n + 1) & ".log"
    End If
  Next
  fso.MoveFile base & ".log", base & "-1.log"
  Err.Clear
  On Error GoTo 0
End Sub

' Hoi /health moi giay, toi da 60 lan, roi mo dashboard (len hay chua cung mo).
Sub MoDashboard()
  Dim port, url, i
  port = sh.ExpandEnvironmentStrings("%NAOTA_PORT%")
  If port = "%NAOTA_PORT%" Or port = "" Then port = "7777"
  url = "http://127.0.0.1:" & port
  For i = 1 To 60
    WScript.Sleep 1000
    If HealthOk(url) Then Exit For
  Next
  OpenAppWindow url
End Sub

Function HealthOk(url)
  Dim http
  HealthOk = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
  http.setTimeouts 2000, 2000, 2000, 2000
  http.Open "GET", url & "/health", False
  http.Send
  If Err.Number = 0 Then HealthOk = (http.Status = 200)
  Err.Clear
  On Error GoTo 0
End Function

' Cua so kieu app (--app=, khong thanh dia chi) nhu NAOTA.bat: Edge truoc, roi Chrome,
' khong co ca hai thi trinh duyet mac dinh.
Sub OpenAppWindow(url)
  Dim browser
  For Each browser In Array( _
      sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%") & "\Microsoft\Edge\Application\msedge.exe", _
      sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Microsoft\Edge\Application\msedge.exe", _
      sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Google\Chrome\Application\chrome.exe", _
      sh.ExpandEnvironmentStrings("%LocalAppData%") & "\Google\Chrome\Application\chrome.exe")
    If fso.FileExists(browser) Then
      sh.Run """" & browser & """ --app=" & url, 1, False
      Exit Sub
    End If
  Next
  sh.Run url, 1, False
End Sub
