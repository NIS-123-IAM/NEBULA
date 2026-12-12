"""The Inno Setup script for the playtest installer (installer/nebula.iss)."""

import re
import unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parent.parent / "installer" / "nebula.iss").read_text(encoding="utf-8")


def section(name: str) -> str:
    match = re.search(rf"^\[{name}\]\n(.*?)(?=^\[|\Z)", SCRIPT, re.S | re.M)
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


if __name__ == "__main__":
    unittest.main()
