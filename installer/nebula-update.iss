; Inno Setup script for a NEBULA update: replaces only what changed since one
; earlier release. Built by tools/build_update.py, which passes:
;   /DFromVersion=<installed version>  /DAppVersion=<new version>
;   /DBuildDir=<dist\NEBULA>  /DOutputDir=<dist>  /DListDir=<folder of the file lists>
; and writes update-files.iss (the changed and new files) and update-delete.iss
; (files the new version no longer has) into ListDir.
;
; It runs only over exactly FromVersion, in the folder that version was
; installed in. It never touches the saved game and settings (%APPDATA%\NEBULA)
; or the AI model (%LOCALAPPDATA%\NEBULA). It uses the full installer's AppId,
; so NEBULA keeps one entry in the installed apps, and its uninstaller (with
; the same questions) removes the old and the new files.

#ifndef FromVersion
  #error FromVersion is required: build updates with tools/build_update.py
#endif
#ifndef AppVersion
  #error AppVersion is required: build updates with tools/build_update.py
#endif
#ifndef BuildDir
  #define BuildDir "..\dist\NEBULA"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef ListDir
  #define ListDir OutputDir
#endif

[Setup]
AppId={{6F1C2B3A-8E4D-4C1B-9A57-3D2E9B0C4A11}
AppName=NEBULA: Lumen
AppVersion={#AppVersion}
AppVerName=NEBULA: Lumen {#AppVersion}
AppPublisher=Corelight Games
DefaultDirName={autopf}\NEBULA
UsePreviousAppDir=yes
DisableDirPage=yes
DefaultGroupName=NEBULA
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=NEBULA-Update-{#FromVersion}-to-{#AppVersion}
UninstallDisplayName=NEBULA: Lumen
UninstallDisplayIcon={app}\NEBULA.exe
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
; The same mutex as the full installer: never two NEBULA setups at once.
SetupMutex=NEBULASetupMutex,Global\NEBULASetupMutex

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel2=This will update NEBULA: Lumen from version {#FromVersion} to {#AppVersion}.%n%nYour saved game, your settings and the downloaded AI model are kept.

[InstallDelete]
#include ListDir + "\update-delete.iss"

[Files]
#include ListDir + "\update-files.iss"

[Run]
Filename: "{app}\NEBULA.exe"; Description: "Start NEBULA now"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Files the game itself writes into its folder (Python's caches), as in nebula.iss.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6F1C2B3A-8E4D-4C1B-9A57-3D2E9B0C4A11}_is1';

// Run only over exactly the version this update was built from.
function InitializeSetup(): Boolean;
var
  Installed, Location: String;
begin
  Result := False;
  if not RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', Installed) then
    Installed := '';
  if Installed = '{#AppVersion}' then
  begin
    SuppressibleMsgBox('NEBULA {#AppVersion} is already installed: there is nothing to update.',
                       mbInformation, MB_OK, IDOK);
    exit;
  end;
  if Installed = '' then
  begin
    SuppressibleMsgBox('NEBULA is not installed on this PC, so there is nothing to update.' + #13#10#13#10 +
                       'Install it with the full installer (NEBULA-Setup.exe) instead.', mbError, MB_OK, IDOK);
    exit;
  end;
  if Installed <> '{#FromVersion}' then
  begin
    SuppressibleMsgBox('This update is for NEBULA {#FromVersion}, but NEBULA ' + Installed + ' is installed.' + #13#10#13#10 +
                       'Download the right update, or the full installer, from the NEBULA releases page.',
                       mbError, MB_OK, IDOK);
    exit;
  end;
  if not RegQueryStringValue(HKCU, UninstallKey, 'InstallLocation', Location) or
     not FileExists(AddBackslash(Location) + 'NEBULA.exe') then
  begin
    SuppressibleMsgBox('The NEBULA folder was not found. Reinstall with the full installer (NEBULA-Setup.exe).',
                       mbError, MB_OK, IDOK);
    exit;
  end;
  Result := True;
end;

#include "uninstall-code.iss"
