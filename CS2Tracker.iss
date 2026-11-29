; CS2 Tracker Inno Setup Script
; Compile with: iscc CS2Tracker.iss
; Requires Inno Setup 6+

[Setup]
AppName=CS2 Account Tracker
AppVersion=1.6.0
AppPublisher=kurtjoshuanesi-byte
AppPublisherURL=https://github.com/kurtjoshuanesi-byte/cs2-tracker
AppSupportURL=https://github.com/kurtjoshuanesi-byte/cs2-tracker
AppUpdatesURL=https://github.com/kurtjoshuanesi-byte/cs2-tracker
DefaultDirName={pf}\CS2 Account Tracker
DefaultGroupName=CS2 Account Tracker
OutputBaseFilename=CS2Tracker_Setup_v1.6.0
Compression=lzma/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableDirPage=no
DisableProgramGroupPage=no
CreateAppDir=yes
UninstallDisplayIcon={app}\CS2Tracker.exe
UninstallDisplayName=CS2 Account Tracker
UninstallFilesDir={app}
UninstallLogMode=new
AllowNoIcons=yes
AllowRootDirectory=no
AlwaysUsePersonalGroup=no

; Architecture
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64

; Languages
Languages=english

; Version Info
VersionInfoVersion=1.6.0
VersionInfoCompany=kurtjoshuanesi-byte
VersionInfoDescription=CS2 Account Tracker
VersionInfoCopyright=Copyright © 2024 kurtjoshuanesi-byte

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; OnlyBelowVersion: 0,6.1

[Files]
; Main executable and dependencies (from --onedir build)
Source: "dist\CS2Tracker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; Icon
Source: "app.ico"; DestDir: "{app}"; Flags: ignoreversion

; License (optional - create if needed)
; Source: "LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\CS2 Account Tracker"; Filename: "{app}\CS2Tracker.exe"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"
Name: "{group}\{cm:UninstallProgram,CS2 Account Tracker}"; Filename: "{uninstallexe}"; WorkingDir: "{app}"
Name: "{commondesktop}\CS2 Account Tracker"; Filename: "{app}\CS2Tracker.exe"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\CS2 Account Tracker"; Filename: "{app}\CS2Tracker.exe"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"; Tasks: quicklaunchicon

[Run]
Filename: "{app}\CS2Tracker.exe"; Description: "{cm:LaunchProgram,CS2 Account Tracker}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\accounts.db"
Type: filesandordirs; Name: "{app}\backups"

[Registry]
; Store install path for auto-updater to find
Root: HKCU; Subkey: "Software\CS2 Account Tracker"; ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"; Flags: uninsdeletekey

[Code]
; Ensure data files are preserved on upgrade
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
end;

; Custom message for data preservation
procedure CurStepChanged(CurStep: TSetupStep);
var
  DataDir: String;
begin
  if CurStep = ssPostInstall then
  begin
    ; Ensure backups folder exists
    if not DirExists(ExpandConstant('{app}\backups')) then
      ForceDirectories(ExpandConstant('{app}\backups'));
  end;
end;


