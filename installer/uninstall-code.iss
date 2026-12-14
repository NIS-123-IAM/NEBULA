// The uninstaller's questions, shared by the full installer (nebula.iss) and
// every update installer (nebula-update.iss): an update replaces the
// uninstaller, so both must carry the same code. Included inside [Code].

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
