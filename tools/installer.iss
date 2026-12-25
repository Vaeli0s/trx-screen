; The installer of TRX Screen. tools/build.py runs this. No admin rights needed.
#ifndef Version
  #define Version "0"
#endif

[Setup]
AppId={{6C0B7E0B-52C1-4E0C-9A55-7E1B8C4F2D31}
AppName=TRX Screen
AppVersion={#Version}
AppVerName=TRX Screen {#Version}
AppPublisher=Spectra
AppPublisherURL=https://spectraprod.com
AppSupportURL=https://github.com/Vaeli0s/trx-screen/issues
AppUpdatesURL=https://github.com/Vaeli0s/trx-screen/releases
VersionInfoVersion={#Version}
DefaultDirName={autopf}\TRX Screen
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SourceDir=..\build
OutputDir=.
OutputBaseFilename=TRX-Screen-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\TRX Screen.exe
UninstallDisplayName=TRX Screen
WizardStyle=modern
WizardSmallImageFile=small.bmp
WizardImageFile=side.bmp
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Tasks]
Name: startup; Description: "Start TRX Screen together with Windows"
Name: desktop; Description: "Put a shortcut on the desktop"

[InstallDelete]
; files of the version before this one
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licences"

[Files]
Source: "TRX Screen\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\TRX Screen"; Filename: "{app}\TRX Screen.exe"
Name: "{autodesktop}\TRX Screen"; Filename: "{app}\TRX Screen.exe"; Tasks: desktop
Name: "{userstartup}\TRX Screen"; Filename: "{app}\TRX Screen.exe"; Parameters: "--no-window"; Tasks: startup

[Run]
Filename: "{app}\TRX Screen.exe"; Description: "Open TRX Screen"; Flags: nowait postinstall skipifsilent

[Code]
procedure CloseApp;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\TRX Screen.exe')) then
    Exec(ExpandConstant('{app}\TRX Screen.exe'), '--close', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseApp;
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { an update with the box left empty takes the old shortcut away }
  if CurStep = ssPostInstall then
  begin
    if not WizardIsTaskSelected('startup') then
      DeleteFile(ExpandConstant('{userstartup}\TRX Screen.lnk'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    CloseApp;
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{localappdata}\TRX Screen')) then
    if SuppressibleMsgBox('Remove your settings, GIFs and pages too?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{localappdata}\TRX Screen'), True, True, True);
end;
