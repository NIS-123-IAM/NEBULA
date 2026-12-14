; Inno Setup script for the NEBULA playtest build (Windows, per user, no admin).
; Built by tools/build_b1.py, which passes:
;   /DAppVersion=...  /DBuildDir=<dist\NEBULA>  /DOutputDir=<dist>
;
; Installs into %LOCALAPPDATA%\Programs\NEBULA, adds a Start menu entry and an
; optional desktop shortcut, shows the licenses, and registers an uninstaller.
; Uninstalling removes the game files, then asks separately before deleting
; the saved game and settings (%APPDATA%\NEBULA) and the downloaded AI model
; (%LOCALAPPDATA%\NEBULA). A silent uninstall keeps both.

#ifndef AppVersion
  #define AppVersion "0.1.0-b1"
#endif
#ifndef BuildDir
  #define BuildDir "..\dist\NEBULA"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif

[Setup]
AppId={{6F1C2B3A-8E4D-4C1B-9A57-3D2E9B0C4A11}
AppName=NEBULA: Lumen
AppVersion={#AppVersion}
AppVerName=NEBULA: Lumen {#AppVersion}
AppPublisher=Corelight Games
DefaultDirName={autopf}\NEBULA
DefaultGroupName=NEBULA
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#OutputDir}\installer-licenses.txt
OutputDir={#OutputDir}
OutputBaseFilename=NEBULA-Setup
UninstallDisplayName=NEBULA: Lumen
UninstallDisplayIcon={app}\NEBULA.exe
Compression=lzma2/normal
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
CloseApplications=yes
; Only one NEBULA setup or uninstall at a time: an install interrupted by
; another (or ended part way) leaves an empty unins000.dat that cannot uninstall.
SetupMutex=NEBULASetupMutex,Global\NEBULASetupMutex

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
; A newer build replaces the game and its runtimes completely (saves live elsewhere).
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\licenses"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\NEBULA Lumen"; Filename: "{app}\NEBULA.exe"; WorkingDir: "{app}"
Name: "{group}\How to play"; Filename: "{app}\HOW-TO-PLAY.txt"
Name: "{group}\Uninstall NEBULA"; Filename: "{uninstallexe}"
Name: "{userdesktop}\NEBULA Lumen"; Filename: "{app}\NEBULA.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\HOW-TO-PLAY.txt"; Description: "Read HOW-TO-PLAY.txt"; Flags: postinstall shellexec skipifsilent unchecked
Filename: "{app}\NEBULA.exe"; Description: "Start NEBULA now"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Files the game itself writes into its folder (Python's caches).
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  SaveDir, ModelDir: String;
begin
  if CurUninstallStep <> usPostUninstall then
    exit;
  SaveDir := ExpandConstant('{userappdata}\NEBULA');
  ModelDir := ExpandConstant('{localappdata}\NEBULA');
  if DirExists(SaveDir) and not UninstallSilent then
    if MsgBox('Also delete your saved game and settings?' + #13#10#13#10 + SaveDir + #13#10#13#10 +
              'Choose No to keep them for a later install.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(SaveDir, True, True, True);
  if DirExists(ModelDir) and not UninstallSilent then
    if MsgBox('Also delete the downloaded AI model (about 2 GB)?' + #13#10#13#10 + ModelDir + #13#10#13#10 +
              'Choose No to keep it, so a later install does not download it again.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ModelDir, True, True, True);
end;
