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
// Everything below drives the hidden bootstrap run and the uninstall clean-up.

const
  // Win32 message and flag that scroll an edit box to its last line.
  ScrollMsg = $0115;
  ToBottom = 7;

var
  BootMemo: TNewMemo;
  BootLogFile, BootLastError, CodeHome: String;
  BootPassed: Boolean;

// Folder of the git clone (program plus the user's brain). bootstrap.ps1 picks the
// same folder when -Dir is left out, and [Icons] point into it.
function CodeDir(Unused: String): String;
begin
  if CodeHome = '' then
    CodeHome := ExpandConstant('{%USERPROFILE}') + '\Naota';
  Result := CodeHome;
end;

// The Check: of the "open now" box on the finish page.
function BootstrapOk: Boolean;
begin
  Result := BootPassed;
end;

function PowerShellExe: String;
begin
  Result := AddBackslash(ExpandConstant('{sys}')) + 'WindowsPowerShell\v1.0\powershell.exe';
end;

// Command line that makes Windows PowerShell run one script file.
function PsFile(const Script: String): String;
begin
  Result := Format('-NoProfile -ExecutionPolicy Bypass -File "%s"', [Script]);
end;

// A read-only box under the progress bar that fills the rest of the Installing page.
// It only appears once the bootstrap starts.
procedure InitializeWizard;
var
  Bar: TNewProgressBar;
begin
  Bar := WizardForm.ProgressGauge;
  BootMemo := TNewMemo.Create(WizardForm.InstallingPage);
  BootMemo.Parent := WizardForm.InstallingPage;
  with BootMemo do
  begin
    SetBounds(Bar.Left, Bar.Top + Bar.Height + ScaleY(12), Bar.Width, 0);
    Height := WizardForm.InnerNotebook.Height - Top;
    Anchors := [akLeft, akTop, akRight, akBottom];
    ReadOnly := True;
    WordWrap := True;
    ScrollBars := ssVertical;
    Font.Name := 'Consolas';
    Visible := False;
  end;
end;

// Steps printed by bootstrap.ps1 and install.ps1 open with a marker like "[A]" or "[1]".
// The marker picks the status text in the person's language; any other line gives ''.
function StepCaption(const U: String): String;
var
  Key: String;
begin
  Key := '';
  if Pos('[A]', U) = 1 then Key := 'Git';
  if Pos('[B]', U) = 1 then Key := 'Clone';
  if Pos('[1]', U) = 1 then Key := 'Python';
  if Pos('[2]', U) = 1 then Key := 'Libs';
  if Pos('[3]', U) = 1 then Key := 'Brains';
  if (Pos('[4]', U) = 1) or (Pos('[5]', U) = 1) then Key := 'Finish';
  if Key = '' then
    Result := ''
  else
    Result := CustomMessage('Step' + Key);
end;

// Drop trailing blanks and a byte order mark that sometimes leads a line.
function CleanLine(const S: String): String;
begin
  Result := TrimRight(S);
  if Length(Result) > 0 then
    if Ord(Result[1]) = $FEFF then
      Result := Copy(Result, 2, Length(Result) - 1);
end;

// install.log in the app folder gets every line, blank ones too.
procedure AppendBootLog(const Line: String);
var
  Rows: TArrayOfString;
begin
  SetArrayLength(Rows, 1);
  Rows[0] := Line;
  SaveStringsToUTF8File(BootLogFile, Rows, True);
end;

// A non-blank line goes into the box, scrolls it, and updates the labels above the bar.
procedure ShowBootLine(const Raw, Shown: String);
var
  StepText: String;
begin
  BootMemo.Lines.Add(Raw);
  SendMessage(BootMemo.Handle, ScrollMsg, ToBottom, 0);
  if Copy(Shown, 1, 5) = '[LOI]' then
    BootLastError := Trim(Copy(Shown, 6, Length(Shown)));
  StepText := StepCaption(Shown);
  with WizardForm do
  begin
    if StepText <> '' then
      StatusLabel.Caption := StepText;
    FilenameLabel.Caption := Shown;
  end;
end;

// Handed to ExecAndLogOutput: runs once per line the hidden bootstrap prints.
procedure BootLine(const S: String; const Error, FirstLine: Boolean);
var
  Raw: String;
begin
  Raw := CleanLine(S);
  AppendBootLog(Raw);
  if Trim(Raw) <> '' then
    ShowBootLine(Raw, Trim(Raw));
end;

// Start a fresh install.log and swap the Installing page over to the bootstrap view.
procedure StartBootPage;
begin
  BootLogFile := AddBackslash(ExpandConstant('{app}')) + 'install.log';
  if FileExists(BootLogFile) then
    DeleteFile(BootLogFile);
  BootMemo.Lines.Clear;
  BootMemo.Visible := True;
end;

// What the failure box quotes: the last "[LOI]" text, or a general sentence when none came.
function LastErrorText: String;
begin
  if BootLastError <> '' then
    Result := BootLastError
  else
    Result := CustomMessage('BootstrapNoDetail');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  rc: Integer;
  args, why: String;
begin
  if CurStep <> ssPostInstall then
    Exit;
  StartBootPage;
  // Nobody can answer a prompt in a console that is never shown, hence -NoPause.
  args := PsFile(ExpandConstant('{app}\bootstrap.ps1')) + ' -Dir "' + CodeDir('') + '" -NoPause';
  with WizardForm do
  begin
    StatusLabel.Caption := CustomMessage('Bootstrapping');
    FilenameLabel.Caption := '';
    // Setup's own files are already copied; a moving bar shows the work is not stuck.
    ProgressGauge.Style := npbstMarquee;
  end;
  try
    BootPassed := ExecAndLogOutput(PowerShellExe, args, '', SW_SHOWNORMAL, ewWaitUntilTerminated, rc, @BootLine) and (rc = 0);
  except
    // Reading the output could not be set up. Fall back to a visible console window
    // that writes its own log, so the install still runs.
    Log('Reading the bootstrap output failed: ' + GetExceptionMessage);
    BootPassed := Exec(PowerShellExe, args + ' -LogFile "' + BootLogFile + '"', '', SW_SHOW, ewWaitUntilTerminated, rc) and (rc = 0);
  end;
  with WizardForm do
  begin
    ProgressGauge.Style := npbstNormal;
    FilenameLabel.Caption := '';
  end;
  if not BootPassed then
  begin
    why := LastErrorText;
    SuppressibleMsgBox(FmtMessage(CustomMessage('BootstrapFailed'), [why, BootLogFile]), mbError, MB_OK, IDOK);
  end;
end;

// When the bootstrap failed, the finish page must not say the install is complete.
procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and not BootPassed then
    with WizardForm do
    begin
      FinishedHeadingLabel.Caption := CustomMessage('NotFinishedTitle');
      FinishedLabel.Caption := FmtMessage(CustomMessage('NotFinishedText'), [BootLogFile]);
    end;
end;

// Run a program with no window and wait for it; its exit code does not matter here.
procedure RunQuiet(const Exe, Params: String);
var
  Code: Integer;
begin
  Exec(Exe, Params, '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Stopper: String;
begin
  case CurUninstallStep of
    usPostUninstall:
      SuppressibleMsgBox(FmtMessage(CustomMessage('DataKept'), [CodeDir('')]), mbInformation, MB_OK, IDOK);
    usUninstall:
      begin
        Stopper := CodeDir('') + '\stop-naota.ps1';
        if FileExists(Stopper) then
          RunQuiet(PowerShellExe, PsFile(Stopper));
        // Startup entry written by install.ps1 and by the dashboard switch (_AUTOSTART_NAME in the server).
        if not RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Naota') then
          Log('No Naota entry in the startup list');
        // Watchdog task (TASK_NAME in server/windows_watchdog.py). Left in place it would keep
        // calling a script that is gone with the folder, and Windows would complain every minute.
        RunQuiet(ExpandConstant('{sys}\schtasks.exe'), '/Delete /TN "Naota Watchdog" /F');
      end;
  end;
end;
