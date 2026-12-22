; NAOTA for Windows: the Inno Setup 6 script behind dist\Naota-Setup.exe
; -------------------------------------------------------------------------
; Build by hand:   iscc /DAppVersion=1.1.0 packaging\windows\naota-setup.iss
; Build on CI:     .github/workflows/desktop-installers.yml, which also uploads the result
;                  to the "desktop" release.
;
; What the .exe carries is tiny on purpose: bootstrap.ps1 and the icon. The real program is
; cloned fresh by bootstrap.ps1, which then calls install.ps1 (see the top of bootstrap.ps1
; for why it has to be a git clone and not a copied folder).
;
; The bootstrap has no window of its own. The [Code] part below catches every line it prints
; with ExecAndLogOutput (Inno Setup 6.3+) and shows it in a box on the Installing page, with
; a marquee bar and a "Step N of 5" caption on top. An earlier version opened a separate
; console instead; it slipped behind the wizard, sat waiting for Enter after an error, and
; froze when clicked, so people thought the installer had hung.
;
; Per-user install (PrivilegesRequired=lowest): the wizard itself never asks for admin.
; winget may still put up one Windows prompt while it fetches Git, Python or Node.
;
; Keep this file in UTF-8 WITH a byte order mark. Without the mark Inno Setup falls back to
; the ANSI code page and the Vietnamese texts turn into garbage.
; -------------------------------------------------------------------------

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppTitle "NAOTA"
#define Publisher "Hoang Ngoc Vuong"
#define RepoUrl "https://github.com/vuongtex/naota"

[Setup]
; --- who the program is (never change AppId: Windows would see a different program) ---
AppId={{8F3C2A51-5D7E-4C0B-9E61-6A2D4B7C9E10}
AppName={#AppTitle}
AppVerName={#AppTitle}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
UninstallDisplayName={#AppTitle}
UninstallDisplayIcon={app}\naota.ico
; --- the version block Windows shows under file Properties ---
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#Publisher}
VersionInfoProductName={#AppTitle}
VersionInfoDescription={#AppTitle} Setup
; --- where and for whom: one fixed folder per user, so no folder or group page ---
DefaultDirName={localappdata}\Programs\NAOTA
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
; --- the file that comes out ---
OutputDir=..\..\dist
OutputBaseFilename=Naota-Setup
SetupIconFile=..\assets\naota.ico
Compression=lzma2
SolidCompression=yes
; --- wizard look ---
; packaging/make_icons.py draws these: the tall picture for the first and last page, the
; square logo for the pages between. There is one file per display scale and Inno takes the
; closest, which keeps the logo crisp at 150% and 200%.
WizardStyle=modern
ShowLanguageDialog=auto
WizardImageStretch=no
WizardImageFile=..\assets\wizard-100.bmp,..\assets\wizard-125.bmp,..\assets\wizard-150.bmp,..\assets\wizard-175.bmp,..\assets\wizard-200.bmp,..\assets\wizard-225.bmp,..\assets\wizard-250.bmp
WizardSmallImageFile=..\assets\wizard-small-100.bmp,..\assets\wizard-small-125.bmp,..\assets\wizard-small-150.bmp,..\assets\wizard-small-175.bmp,..\assets\wizard-small-200.bmp,..\assets\wizard-small-225.bmp,..\assets\wizard-small-250.bmp
; --- code signature, only when CI has a certificate ---
; The workflow then defines Sign (/DSign) and hands over the matching /Snaota=... tool line.
; Without them the build stays unsigned, exactly as before.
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
; Start menu and Desktop both go through wscript + open-naota.vbs: no console window, and a
; second click just brings the window forward rather than restarting the server (the reason
; is written at the top of open-naota.vbs).
Name: "{autoprograms}\NAOTA"; Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{code:CodeDir}\open-naota.vbs"""; WorkingDir: "{code:CodeDir}"; IconFilename: "{app}\naota.ico"
Name: "{autodesktop}\NAOTA"; Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{code:CodeDir}\open-naota.vbs"""; WorkingDir: "{code:CodeDir}"; IconFilename: "{app}\naota.ico"; Tasks: desktopicon
Name: "{autoprograms}\{cm:StopApp}"; Filename: "{code:CodeDir}\stop-naota.bat"; WorkingDir: "{code:CodeDir}"; IconFilename: "{app}\naota.ico"

[Run]
Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{code:CodeDir}\open-naota.vbs"""; Description: "{cm:LaunchNow}"; Flags: postinstall nowait skipifsilent; Check: BootstrapOk

[UninstallDelete]
Type: files; Name: "{app}\install.log"

[Code]
// Two jobs live here: running bootstrap.ps1 out of sight while the wizard shows what it
// prints, and tidying up after the program on uninstall.

const
  // Win32 WM_VSCROLL and its SB_BOTTOM code: jump the log box to its last line.
  MsgVScroll = $0115;
  ScrollToEnd = 7;

var
  BootMemo: TNewMemo;      // the line box on the Installing page
  BootLogFile: String;     // install.log in the app folder, every line the bootstrap printed
  BootLastError: String;   // text of the latest "[LOI]" line, quoted if the run fails
  BootPassed: Boolean;     // the bootstrap ended with exit code 0

// The git clone that holds the program and the owner's brain. bootstrap.ps1 lands in the
// same place when it gets no -Dir, and the shortcuts in [Icons] point here.
function CodeDir(Param: String): String;
begin
  Result := ExpandConstant('{%USERPROFILE}') + '\Naota';
end;

// Check: of the "start now" box on the last page. Only offered after a good run.
function BootstrapOk: Boolean;
begin
  Result := BootPassed;
end;

function PowerShellExe: String;
begin
  Result := AddBackslash(ExpandConstant('{sys}')) + 'WindowsPowerShell\v1.0\powershell.exe';
end;

// Arguments for Windows PowerShell to run exactly one .ps1 file.
function PsFile(const Script: String): String;
begin
  Result := '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '"';
end;

// Wizard start: make the (still hidden) log box, sized to fill the Installing page from
// just under the progress bar down to the bottom edge.
procedure InitializeWizard;
var
  Gauge: TNewProgressBar;
  TopEdge: Integer;
begin
  Gauge := WizardForm.ProgressGauge;
  BootMemo := TNewMemo.Create(WizardForm.InstallingPage);
  BootMemo.Parent := WizardForm.InstallingPage;
  TopEdge := Gauge.Top + Gauge.Height + ScaleY(12);
  with BootMemo do
  begin
    Visible := False;
    Font.Name := 'Consolas';
    ScrollBars := ssVertical;
    WordWrap := True;
    ReadOnly := True;
    SetBounds(Gauge.Left, TopEdge, Gauge.Width, WizardForm.InnerNotebook.Height - TopEdge);
    Anchors := [akLeft, akTop, akRight, akBottom];
  end;
end;

// bootstrap.ps1 and install.ps1 start each step with a tag such as "[A]" or "[3]".
// A tagged line becomes the status caption, in the language the wizard runs in;
// an untagged line gives back an empty string.
function StepCaption(const U: String): String;
begin
  Result := '';
  if Pos('[A]', U) = 1 then
    Result := CustomMessage('StepGit')
  else if Pos('[B]', U) = 1 then
    Result := CustomMessage('StepClone')
  else if Pos('[1]', U) = 1 then
    Result := CustomMessage('StepPython')
  else if Pos('[2]', U) = 1 then
    Result := CustomMessage('StepLibs')
  else if Pos('[3]', U) = 1 then
    Result := CustomMessage('StepBrains')
  else if (Pos('[4]', U) = 1) or (Pos('[5]', U) = 1) then
    Result := CustomMessage('StepFinish');
end;

// One more row at the end of install.log (empty rows included, so the file is complete).
procedure LogToFile(const Row: String);
var
  One: TArrayOfString;
begin
  SetArrayLength(One, 1);
  One[0] := Row;
  SaveStringsToUTF8File(BootLogFile, One, True);
end;

// ExecAndLogOutput calls this for every line the hidden bootstrap writes.
procedure BootLine(const Line: String; const IsError, IsFirst: Boolean);
var
  Row, Bare, Caption: String;
begin
  // Trailing spaces go, and so does a stray byte order mark in front.
  Row := TrimRight(Line);
  if Row <> '' then
    if Ord(Row[1]) = $FEFF then
      Delete(Row, 1, 1);
  LogToFile(Row);

  Bare := Trim(Row);
  if Bare = '' then
    Exit;
  BootMemo.Lines.Add(Row);
  SendMessage(BootMemo.Handle, MsgVScroll, ScrollToEnd, 0);
  if Copy(Bare, 1, 5) = '[LOI]' then
    BootLastError := Trim(Copy(Bare, 6, Length(Bare)));
  Caption := StepCaption(Bare);
  if Caption <> '' then
    WizardForm.StatusLabel.Caption := Caption;
  WizardForm.FilenameLabel.Caption := Bare;
end;

// After the files are copied: run the bootstrap, show its lines, report a failure.
procedure CurStepChanged(Step: TSetupStep);
var
  rc: Integer;
  args, why: String;
begin
  if Step <> ssPostInstall then
    Exit;

  // Fresh log, and the box takes over the Installing page.
  BootLogFile := AddBackslash(ExpandConstant('{app}')) + 'install.log';
  if FileExists(BootLogFile) then
    DeleteFile(BootLogFile);
  BootMemo.Lines.Clear;
  BootMemo.Visible := True;

  // -NoPause: the console is never on screen, so no one could press a key in it.
  args := PsFile(ExpandConstant('{app}\bootstrap.ps1')) + ' -Dir "' + CodeDir('') + '" -NoPause';

  with WizardForm do
  begin
    StatusLabel.Caption := CustomMessage('Bootstrapping');
    FilenameLabel.Caption := '';
    // Copying is done, so the bar would sit at 100%. A marquee says work is still going on.
    ProgressGauge.Style := npbstMarquee;
  end;
  try
    BootPassed := ExecAndLogOutput(PowerShellExe, args, '', SW_SHOWNORMAL, ewWaitUntilTerminated, rc, @BootLine) and (rc = 0);
  except
    // Capturing the output failed to start. Run it in a visible console that keeps its own
    // log file instead, so the install still happens.
    Log('Reading the bootstrap output failed: ' + GetExceptionMessage);
    BootPassed := Exec(PowerShellExe, args + ' -LogFile "' + BootLogFile + '"', '', SW_SHOW, ewWaitUntilTerminated, rc) and (rc = 0);
  end;
  with WizardForm do
  begin
    FilenameLabel.Caption := '';
    ProgressGauge.Style := npbstNormal;
  end;

  if BootPassed then
    Exit;
  // Quote the latest "[LOI]" text; with none, a general sentence.
  if BootLastError <> '' then
    why := BootLastError
  else
    why := CustomMessage('BootstrapNoDetail');
  SuppressibleMsgBox(FmtMessage(CustomMessage('BootstrapFailed'), [why, BootLogFile]), mbError, MB_OK, IDOK);
end;

// A failed bootstrap must not end on a page that says everything is installed.
procedure CurPageChanged(PageID: Integer);
begin
  if PageID <> wpFinished then
    Exit;
  if BootPassed then
    Exit;
  with WizardForm do
  begin
    FinishedHeadingLabel.Caption := CustomMessage('NotFinishedTitle');
    FinishedLabel.Caption := FmtMessage(CustomMessage('NotFinishedText'), [BootLogFile]);
  end;
end;

// Start a program without a window and wait; whatever it returns is ignored.
procedure RunQuiet(const Exe, Params: String);
var
  Ignored: Integer;
begin
  Exec(Exe, Params, '', SW_HIDE, ewWaitUntilTerminated, Ignored);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Stopper: String;
begin
  if Step = usUninstall then
  begin
    // Stop the running server before its files disappear.
    Stopper := CodeDir('') + '\stop-naota.ps1';
    if FileExists(Stopper) then
      RunQuiet(PowerShellExe, PsFile(Stopper));
    // The login entry that install.ps1 and the dashboard switch both write
    // (_AUTOSTART_NAME on the server side).
    if not RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Naota') then
      Log('No Naota entry in the startup list');
    // The scheduled watchdog (TASK_NAME in server/windows_watchdog.py). Kept, it would call
    // a script that no longer exists and Windows would show an error every minute.
    RunQuiet(ExpandConstant('{sys}\schtasks.exe'), '/Delete /TN "Naota Watchdog" /F');
  end
  else if Step = usPostUninstall then
    SuppressibleMsgBox(FmtMessage(CustomMessage('DataKept'), [CodeDir('')]), mbInformation, MB_OK, IDOK);
end;
