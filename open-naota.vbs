' ----------------------------------------------------------------------------
' open-naota.vbs: the target of the NAOTA icons on the Desktop and in the Start menu.
'
' Everything happens in start-naota.vbs. /show opens the window of a server that already
' runs and starts one otherwise; it never stops a running server, so clicking the icon a
' second time does not kill the background jobs. No console window.
'
' ASCII only: wscript reads this file in the ANSI code page.
' ----------------------------------------------------------------------------
Option Explicit
Dim fso, sh, root
Set fso = WScript.CreateObject("Scripting.FileSystemObject")
Set sh = WScript.CreateObject("WScript.Shell")
root = fso.GetFile(WScript.ScriptFullName).ParentFolder.Path
sh.Run "wscript.exe //nologo """ & root & "\start-naota.vbs"" /show", 0, False
