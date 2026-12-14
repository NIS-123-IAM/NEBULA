"""The Inno Setup script for the playtest installer (installer/nebula.iss)."""

import re
import unittest
from pathlib import Path

INSTALLER = Path(__file__).resolve().parent.parent / "installer"


def read_script(name: str) -> str:
    """An installer script with its #include "file" lines replaced by the files, as Inno does."""
    text = (INSTALLER / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    return re.sub(r'^#include "([^"]+)"$', lambda m: read_script(m.group(1)), text, flags=re.M)


SCRIPT = read_script("nebula.iss")
UPDATE = read_script("nebula-update.iss")


def section(name: str, script: str = SCRIPT) -> str:
    match = re.search(rf"^\[{name}\]\n(.*?)(?=^\[|\Z)", script, re.S | re.M)
    return match.group(1) if match else ""


class InstallerScriptTests(unittest.TestCase):
    def test_installs_per_user_without_admin_rights(self) -> None:
        setup = section("Setup")
        self.assertIn("PrivilegesRequired=lowest", setup)
        self.assertIn("DefaultDirName={autopf}\\NEBULA", setup)  # %LOCALAPPDATA%\Programs for a user install
        self.assertIn("ArchitecturesAllowed=x64compatible", setup)

    def test_shows_the_licenses_and_writes_nebula_setup(self) -> None:
        setup = section("Setup")
        self.assertIn("LicenseFile={#OutputDir}\\installer-licenses.txt", setup)
        self.assertIn("OutputBaseFilename=NEBULA-Setup", setup)

    def test_adds_a_start_menu_entry_and_an_optional_desktop_shortcut(self) -> None:
        icons = section("Icons")
        self.assertRegex(icons, r'Name: "\{group\}\\[^"]+"; Filename: "\{app\}\\NEBULA.exe"')
        self.assertRegex(icons, r'Name: "\{userdesktop\}\\[^"]+"; Filename: "\{app\}\\NEBULA.exe".*Tasks: desktopicon')
        self.assertIn('Name: "desktopicon"', section("Tasks"))

    def test_shortcut_names_are_valid_windows_file_names(self) -> None:
        # A colon would turn the shortcut into a hidden stream of a file named "NEBULA".
        for name in re.findall(r'^Name: "\{[a-z]+\}\\([^"]+)"', section("Icons"), re.M):
            self.assertIsNone(re.search(r'[<>:"/\\|?*]', name), name)

    def test_two_setups_or_uninstalls_never_overlap(self) -> None:
        self.assertIn("SetupMutex=NEBULASetupMutex", section("Setup"))

    def test_uninstall_asks_before_deleting_saves_and_the_model(self) -> None:
        code = section("Code")
        self.assertIn("usPostUninstall", code)
        self.assertIn("{userappdata}\\NEBULA", code)
        self.assertIn("{localappdata}\\NEBULA", code)
        self.assertEqual(code.count("MsgBox("), 2)
        self.assertEqual(code.count("= IDYES then"), 2)
        self.assertIn("not UninstallSilent", code)
        self.assertIn("MB_DEFBUTTON2", code)  # "No" is the default answer



class UpdateScriptTests(unittest.TestCase):
    """U1 Part C: the update installer (installer/nebula-update.iss)."""

    def test_it_is_the_same_app_so_one_uninstall_entry_remains(self) -> None:
        app_id = re.search(r"^AppId=(.+)$", SCRIPT, re.M).group(1)
        self.assertIn(f"AppId={app_id}", section("Setup", UPDATE))
        self.assertIn(app_id.strip("{").replace("{", ""), section("Code", UPDATE))  # the registry key it checks
        for line in ("PrivilegesRequired=lowest", "UsePreviousAppDir=yes", "DisableDirPage=yes",
                     "SetupMutex=NEBULASetupMutex"):
            self.assertIn(line, section("Setup", UPDATE))

    def test_it_runs_only_over_the_version_it_was_built_from(self) -> None:
        code = section("Code", UPDATE)
        self.assertIn("function InitializeSetup(): Boolean;", code)
        self.assertIn("'DisplayVersion'", code)
        self.assertIn("Installed <> '{#FromVersion}'", code)
        self.assertIn("Installed = '{#AppVersion}'", code)
        self.assertIn("'InstallLocation'", code)
        self.assertIn("Result := True;", code)

    def test_its_uninstaller_keeps_the_same_questions(self) -> None:
        full = re.search(r"procedure CurUninstallStepChanged.*?^end;", SCRIPT, re.S | re.M).group(0)
        update = re.search(r"procedure CurUninstallStepChanged.*?^end;", UPDATE, re.S | re.M).group(0)
        self.assertEqual(full, update)
        entries = lambda script: [l for l in section("UninstallDelete", script).splitlines() if l and not l.startswith(";")]
        self.assertEqual(entries(UPDATE), entries(SCRIPT))

    def test_it_ships_only_the_listed_files_and_never_wipes_folders(self) -> None:
        self.assertIn('#include ListDir + "\\update-files.iss"', section("Files", UPDATE))
        self.assertIn('#include ListDir + "\\update-delete.iss"', section("InstallDelete", UPDATE))
        self.assertNotIn("filesandordirs", section("InstallDelete", UPDATE))
        self.assertNotIn("recursesubdirs", UPDATE)

    def test_it_never_touches_saves_settings_or_the_model_while_updating(self) -> None:
        before_uninstall = UPDATE.split("procedure CurUninstallStepChanged")[0]
        self.assertNotIn("{userappdata}", before_uninstall)
        self.assertNotIn("{localappdata}", before_uninstall)

    def test_full_installer_code_comments_are_pascal(self) -> None:
        # A ";" comment inside [Code] does not compile.
        for script in (SCRIPT, UPDATE):
            self.assertIsNone(re.search(r"^;", section("Code", script), re.M))


if __name__ == "__main__":
    unittest.main()
