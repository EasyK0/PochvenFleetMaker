; Inno Setup script. The release workflow passes the version: ISCC /DAppVersion=x.y.z packaging\installer.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6B0E3C5E-7C1B-4E0C-9A39-5F2B6E1D7A44}
AppName=PochvenFleetMaker
AppVersion={#AppVersion}
AppPublisher=EasyK0
AppPublisherURL=https://github.com/EasyK0/PochvenFleetMaker
; Installed for the current user only, so no administrator rights are asked for.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\PochvenFleetMaker
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=PochvenFleetMakerSetup-{#AppVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\PochvenFleetMaker.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Files of an older version that the new one no longer has.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\PochvenFleetMaker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\PochvenFleetMaker"; Filename: "{app}\PochvenFleetMaker.exe"
Name: "{autodesktop}\PochvenFleetMaker"; Filename: "{app}\PochvenFleetMaker.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PochvenFleetMaker.exe"; Description: "{cm:LaunchProgram,PochvenFleetMaker}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM PochvenFleetMaker.exe /F"; Flags: runhidden; RunOnceId: "StopApp"

[Code]
// The app keeps running without a window for the hotkeys, so stop it before its files are replaced.
// Its data is saved after every change, nothing is lost.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM PochvenFleetMaker.exe /F', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
