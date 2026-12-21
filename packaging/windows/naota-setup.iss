; ============================================================
; naota-setup.iss: the Windows installer, built with Inno Setup 6 into dist\Naota-Setup.exe.
;
;   iscc /DAppVersion=1.1.0 packaging\windows\naota-setup.iss
;
; .github/workflows/desktop-installers.yml builds it and puts it on the "desktop" release.
; The .exe holds only bootstrap.ps1 and the icon. bootstrap.ps1 clones the current Naota and
; hands over to install.ps1; its header explains why a git clone.
;
; The bootstrap runs hidden. Each line it prints lands in a box on the Installing page
; (ExecAndLogOutput, needs Inno Setup 6.3 or newer), under a moving bar and a "Step 2 of 5"
; caption. It used to run in its own console, which hid behind the wizard, waited for Enter
; after an error or froze when clicked, so the wizard seemed stuck for good.
;
; Installs per user: the wizard never asks for admin rights (PrivilegesRequired=lowest).
; winget may still show one Windows permission prompt for Git, Python or Node.
;
; Saved as UTF-8 WITH a BOM. Without one Inno Setup reads the file in the ANSI code page and
; the Vietnamese messages below come out garbled.
; ============================================================

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppTitle "NAOTA"
#define Publisher "Hoang Ngoc Vuong"
#define RepoUrl "https://github.com/vuongtex/naota"

[Setup]
; Identity. AppId must never change, or Windows treats a new build as a different program.
AppId={{8F3C2A51-5D7E-4C0B-9E61-6A2D4B7C9E10}
AppName={#AppTitle}
AppVerName={#AppTitle}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
VersionInfoCompany={#Publisher}
VersionInfoDescription={#AppTitle} Setup
VersionInfoProductName={#AppTitle}
VersionInfoVersion={#AppVersion}
; Where it goes: a fixed per-user folder, no folder or Start menu group pages.
DefaultDirName={localappdata}\Programs\NAOTA
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=no
; Output file and its icons.
OutputDir=..\..\dist
OutputBaseFilename=Naota-Setup
SetupIconFile=..\assets\naota.ico
UninstallDisplayIcon={app}\naota.ico
UninstallDisplayName={#AppTitle}
Compression=lzma2
SolidCompression=yes
; Look of the wizard. The pictures come from packaging/make_icons.py: the tall one on the first
; and last pages, the small corner logo in between. One file per display scale; Inno picks the
; nearest, so the logo stays sharp at 150% or 200%.
WizardStyle=modern
ShowLanguageDialog=auto
WizardImageFile=..\assets\wizard-100.bmp,..\assets\wizard-125.bmp,..\assets\wizard-150.bmp,..\assets\wizard-175.bmp,..\assets\wizard-200.bmp,..\assets\wizard-225.bmp,..\assets\wizard-250.bmp
WizardSmallImageFile=..\assets\wizard-small-100.bmp,..\assets\wizard-small-125.bmp,..\assets\wizard-small-150.bmp,..\assets\wizard-small-175.bmp,..\assets\wizard-small-200.bmp,..\assets\wizard-small-225.bmp,..\assets\wizard-small-250.bmp
WizardImageStretch=no
; Signing happens only when CI holds a certificate: the workflow then passes /DSign and the
; matching /Snaota=... command. Otherwise the build is unsigned, as it has always been.
#ifdef Sign
SignTool=naota
SignedUninstaller=yes
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
#if FileExists(AddBackslash(SourcePath) + "Vietnamese.isl")
Name: "vi"; MessagesFile: "Vietnamese.isl"
#endif

[CustomMessages]
en.DesktopIconTask=Add a NAOTA icon to the Desktop
en.LaunchNow=Start NAOTA now
en.StopApp=Stop NAOTA
en.Bootstrapping=Looking at this computer and adding whatever is missing. It takes a few minutes.
en.StepGit=Step 1 of 5: Git
en.StepClone=Step 2 of 5: getting Naota
en.StepPython=Step 3 of 5: Python
en.StepLibs=Step 4 of 5: Python libraries (this one takes longest)
en.StepBrains=Step 5 of 5: the AI brains (Claude Code, Codex, Antigravity, Grok)
en.StepFinish=Nearly there: last touches
en.BootstrapFailed=Setup stopped before the end:%n%n%1%n%nFix that and run Naota-Setup.exe again. Finished steps are not repeated.%n%nComplete log: %2
en.BootstrapNoDetail=An install step ended with an error.
en.NotFinishedTitle=NAOTA is not fully installed
en.NotFinishedText=An install step did not complete. Run Naota-Setup.exe again; finished steps are not repeated.%n%nLog: %1
en.DataKept=NAOTA has been removed.%n%nYour brain (notes, memory, settings) is still here:%n%1%n%nTo remove everything, delete that folder yourself.
#if FileExists(AddBackslash(SourcePath) + "Vietnamese.isl")
vi.DesktopIconTask=Thêm biểu tượng NAOTA ra Desktop
vi.LaunchNow=Mở NAOTA luôn
vi.StopApp=Tắt NAOTA
vi.Bootstrapping=Đang xem máy còn thiếu gì và cài vào. Mất vài phút.
vi.StepGit=Bước 1/5: Git
vi.StepClone=Bước 2/5: tải Naota
vi.StepPython=Bước 3/5: Python
vi.StepLibs=Bước 4/5: thư viện Python (bước này lâu nhất)
vi.StepBrains=Bước 5/5: các bộ não AI (Claude Code, Codex, Antigravity, Grok)
vi.StepFinish=Gần xong: hoàn tất
vi.BootstrapFailed=Cài đặt dừng giữa chừng:%n%n%1%n%nSửa chỗ đó rồi chạy lại Naota-Setup.exe. Bước nào xong rồi sẽ không làm lại.%n%nNhật ký đầy đủ: %2
vi.BootstrapNoDetail=Một bước cài đặt bị lỗi.
vi.NotFinishedTitle=NAOTA chưa cài xong hẳn
vi.NotFinishedText=Còn một bước cài chưa xong. Chạy lại Naota-Setup.exe, bước nào xong rồi sẽ không làm lại.%n%nNhật ký: %1
vi.DataKept=Đã gỡ NAOTA.%n%nBộ não của bạn (ghi chú, trí nhớ, cài đặt) vẫn còn ở:%n%1%n%nMuốn xoá hết thì tự xoá thư mục đó.
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIconTask}"

[Files]
Source: "bootstrap.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\naota.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; The icons run open-naota.vbs through wscript: no console, and clicking again only brings the
; window back instead of restarting the server (the header of open-naota.vbs says why).
Name: "{autoprograms}\NAOTA"; Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{code:CodeDir}\open-naota.vbs"""; WorkingDir: "{code:CodeDir}"; IconFilename: "{app}\naota.ico"
Name: "{autodesktop}\NAOTA"; Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{code:CodeDir}\open-naota.vbs"""; WorkingDir: "{code:CodeDir}"; IconFilename: "{app}\naota.ico"; Tasks: desktopicon
Name: "{autoprograms}\{cm:StopApp}"; Filename: "{code:CodeDir}\stop-naota.bat"; WorkingDir: "{code:CodeDir}"; IconFilename: "{app}\naota.ico"

[Run]
Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{code:CodeDir}\open-naota.vbs"""; Description: "{cm:LaunchNow}"; Flags: postinstall nowait skipifsilent; Check: BootstrapOk

[UninstallDelete]
Type: files; Name: "{app}\install.log"

[Code]
const
  WM_VSCROLL = $0115;
  SB_BOTTOM = 7;

var
  BootOk: Boolean;          { True once bootstrap.ps1 ended with exit code 0 }
  BootMemo: TNewMemo;       { the box on the Installing page that shows the bootstrap output }
  BootLogFile: String;      { those same lines on disk, in install.log inside the app folder }
  BootLastError: String;    { text of the latest "[LOI] ..." line, for the failure message }

{ The clone with the code and the user's brain. bootstrap.ps1 defaults -Dir to the same folder. }
function CodeDir(Param: String): String;
begin
  Result := ExpandConstant('{%USERPROFILE}') + '\Naota';
end;

{ Check: of the "Open NAOTA now" box on the last page. }
function BootstrapOk: Boolean;
begin
  Result := BootOk;
end;

function PowerShellExe: String;
begin
  Result := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
end;

{ Build the output box below the progress bar, filling the empty lower half of the
  Installing page. It stays hidden while Setup copies its own files. }
procedure InitializeWizard;
var
  Gauge: TNewProgressBar;
begin
  Gauge := WizardForm.ProgressGauge;
  BootMemo := TNewMemo.Create(WizardForm);
  BootMemo.Parent := WizardForm.InstallingPage;
  BootMemo.Left := Gauge.Left;
  BootMemo.Top := Gauge.Top + Gauge.Height + ScaleY(12);
  BootMemo.Width := Gauge.Width;
  BootMemo.Height := WizardForm.InnerNotebook.Height - BootMemo.Top;
  BootMemo.Anchors := [akLeft, akTop, akRight, akBottom];
  BootMemo.ScrollBars := ssVertical;
  BootMemo.WordWrap := True;
  BootMemo.ReadOnly := True;
  BootMemo.Font.Name := 'Consolas';
  BootMemo.Visible := False;
end;

{ Each step of bootstrap.ps1 and install.ps1 starts with a marker such as "[A] ..." or
  "[1] ...". Map the marker to the caption in the person's language ('' when the line is not a
  step); the raw line still goes into the box. }
function StepCaption(const U: String): String;
var
  Key: String;
begin
  Key := '';
  if Pos('[A]', U) = 1 then Key := 'StepGit'
  else if Pos('[B]', U) = 1 then Key := 'StepClone'
  else if Pos('[1]', U) = 1 then Key := 'StepPython'
  else if Pos('[2]', U) = 1 then Key := 'StepLibs'
  else if Pos('[3]', U) = 1 then Key := 'StepBrains'
  else if (Pos('[4]', U) = 1) or (Pos('[5]', U) = 1) then Key := 'StepFinish';
  if Key = '' then
    Result := ''
  else
    Result := CustomMessage(Key);
end;

{ Add one line to install.log. }
procedure AppendBootLog(const T: String);
var
  One: TArrayOfString;
begin
  SetArrayLength(One, 1);
  One[0] := T;
  SaveStringsToUTF8File(BootLogFile, One, True);
end;

{ ExecAndLogOutput calls this for each line the hidden bootstrap prints. }
procedure BootLine(const S: String; const Error, FirstLine: Boolean);
var
  T, U, Cap: String;
begin
  T := TrimRight(S);
  { A stray byte order mark at the start of a line is dropped. }
  if (Length(T) > 0) and (Ord(T[1]) = $FEFF) then
    Delete(T, 1, 1);
  AppendBootLog(T);
  U := Trim(T);
  if U = '' then
    Exit;
  BootMemo.Lines.Add(T);
  SendMessage(BootMemo.Handle, WM_VSCROLL, SB_BOTTOM, 0);
  if Pos('[LOI]', U) = 1 then
    BootLastError := Trim(Copy(U, 6, Length(U)));
  Cap := StepCaption(U);
  if Cap <> '' then
    WizardForm.StatusLabel.Caption := Cap;
  WizardForm.FilenameLabel.Caption := U;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  rc: Integer;
  args, why: String;
  ran: Boolean;
begin
  if CurStep <> ssPostInstall then
    Exit;
  BootLogFile := ExpandConstant('{app}\install.log');
  DeleteFile(BootLogFile);
  BootLastError := '';
  WizardForm.StatusLabel.Caption := CustomMessage('Bootstrapping');
  WizardForm.FilenameLabel.Caption := '';
  { Setup has copied its own files, so a normal bar would sit at 100% for minutes. A
    marquee bar shows that work goes on. }
  WizardForm.ProgressGauge.Style := npbstMarquee;
  BootMemo.Lines.Clear;
  BootMemo.Visible := True;
  { -NoPause, because nobody can press Enter in a console that is not shown. }
  args := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\bootstrap.ps1') +
          '" -Dir "' + CodeDir('') + '" -NoPause';
  rc := -1;
  try
    ran := ExecAndLogOutput(PowerShellExe, args, '', SW_SHOWNORMAL, ewWaitUntilTerminated, rc, @BootLine);
  except
    { Capturing the output failed (very rare). Run it in a window of its own instead, the way
      it used to be, so the install still takes place. }
    Log(GetExceptionMessage);
    ran := Exec(PowerShellExe, args + ' -LogFile "' + BootLogFile + '"', '', SW_SHOW, ewWaitUntilTerminated, rc);
  end;
  BootOk := ran and (rc = 0);
  WizardForm.ProgressGauge.Style := npbstNormal;
  WizardForm.FilenameLabel.Caption := '';
  if BootOk then
    Exit;
  why := BootLastError;
  if why = '' then
    why := CustomMessage('BootstrapNoDetail');
  SuppressibleMsgBox(FmtMessage(CustomMessage('BootstrapFailed'), [why, BootLogFile]), mbError, MB_OK, IDOK);
end;

{ After a failed bootstrap the last page must not claim that Setup finished installing. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID <> wpFinished) or BootOk then
    Exit;
  WizardForm.FinishedHeadingLabel.Caption := CustomMessage('NotFinishedTitle');
  WizardForm.FinishedLabel.Caption := FmtMessage(CustomMessage('NotFinishedText'), [BootLogFile]);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  rc: Integer;
  stopScript: String;
begin
  case CurUninstallStep of
    usUninstall:
      begin
        stopScript := CodeDir('') + '\stop-naota.ps1';
        if FileExists(stopScript) then
          Exec(PowerShellExe, '-NoProfile -ExecutionPolicy Bypass -File "' + stopScript + '"', '', SW_HIDE, ewWaitUntilTerminated, rc);
        { The Run entry that install.ps1 and the dashboard switch write (_AUTOSTART_NAME on the server side). }
        RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Naota');
        { The watchdog task (TASK_NAME in server/windows_watchdog.py). If it stayed, it would call a
          script that disappears with the folder, and Windows would say "Can not find script file"
          every minute. }
        Exec(ExpandConstant('{sys}\schtasks.exe'), '/Delete /TN "Naota Watchdog" /F', '', SW_HIDE, ewWaitUntilTerminated, rc);
      end;
    usPostUninstall:
      SuppressibleMsgBox(FmtMessage(CustomMessage('DataKept'), [CodeDir('')]), mbInformation, MB_OK, IDOK);
  end;
end;
