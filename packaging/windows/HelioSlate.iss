#define MyAppName "HelioSlate"
#define MyAppVersion "0.13.10"
#define MyAppPublisher "HelioSlate"
#define MyAppExeName "HelioSlate.exe"

[Setup]
AppId={{9A4C8A5F-4501-4B8E-BAE8-4481149EB5D2}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\HelioSlate
DefaultGroupName=HelioSlate
AllowNoIcons=yes
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=HelioSlate-Setup-{#MyAppVersion}
SetupIconFile=..\icons\helioslate.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}
CloseApplications=yes
CloseApplicationsFilter=HelioSlate.exe
RestartApplications=no
UsePreviousAppDir=yes
CreateUninstallRegKey=yes
Uninstallable=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
Name: "autostart"; Description: "Start HelioSlate with Windows"; GroupDescription: "Collection:"

[Files]
Source: "..\..\dist\HelioSlate\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove stale bundled runtime files from an older version before copying the update.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\lib"

[Icons]
Name: "{group}\HelioSlate"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\HelioSlate"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\HelioSlate"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--minimized"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch HelioSlate"; Flags: nowait postinstall skipifsilent

[Code]
function TailscaleInstalled(): Boolean;
begin
  Result :=
    FileExists(GetEnv('ProgramFiles') + '\Tailscale\tailscale.exe') or
    FileExists(ExpandConstant('{localappdata}\Tailscale\tailscale.exe'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  { Close every installed or orphaned HelioSlate process tree before replacement. }
  Exec(ExpandConstant('{sys}\taskkill.exe'),
    '/F /T /IM HelioSlate.exe',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(500);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and (not WizardSilent()) and
    (not TailscaleInstalled()) then
  begin
    MsgBox(
      'HelioSlate installed successfully. Local monitoring is ready.' + #13#10 + #13#10 +
      'Remote access is optional. To view HelioSlate from a phone or another computer, install Tailscale on that device and sign in with the viewer''s own Tailscale account. Google is not required.' + #13#10 + #13#10 +
      'The household owner can enable a computer-specific invitation website, send invitations, and approve viewers from Household Access.',
      mbInformation, MB_OK);
  end;
end;

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
