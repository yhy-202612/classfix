import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox

from evetech import shortcuts


class ShortcutTest(unittest.TestCase):
    def test_known_folder_falls_back_off_windows(self):
        fallback = Path("fallback")
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(shortcuts._known_folder(shortcuts.DESKTOP, fallback), fallback)

    def test_desktop_and_start_menu_fall_back_off_windows(self):
        with patch.object(sys, "platform", "linux"), \
             patch.dict("os.environ", {"APPDATA": r"C:\Users\teacher\AppData\Roaming"}):
            self.assertEqual(shortcuts.start_menu_directory().name, "Programs")
            self.assertEqual(shortcuts.start_menu_directory().parent.name, "Start Menu")
            self.assertEqual(shortcuts.desktop_directory(), Path.home() / "Desktop")

    def test_create_shortcut_writes_target_and_reports_result(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            link, target = root / "Desktop" / "EveTech.lnk", root / "EveTech" / "EveTech.exe"
            target.parent.mkdir()
            target.write_bytes(b"exe")

            def fake_run(arguments, **_kwargs):
                # The PowerShell script is UTF-16LE base64; decode only to check the
                # target path, then create the file like WScript.Shell would.
                encoded = arguments[arguments.index("-EncodedCommand") + 1]
                import base64
                script = base64.b64decode(encoded).decode("utf-16le")
                assert str(target) in script
                assert str(link) in script
                link.parent.mkdir(parents=True, exist_ok=True)
                link.write_bytes(b"shortcut")
                return subprocess.CompletedProcess(arguments, 0, b"", b"")

            with patch.object(shortcuts.subprocess, "run", side_effect=fake_run) as run:
                self.assertTrue(shortcuts.create_shortcut(link, target))
            self.assertEqual(run.call_args.args[0][0], "powershell.exe")
            self.assertTrue(link.is_file())

            with patch.object(shortcuts.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
                self.assertFalse(shortcuts.create_shortcut(link.with_name("other.lnk"), target))

    def test_install_shortcuts_uses_resolved_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            executable = root / "app" / "EveTech.exe"
            executable.parent.mkdir()
            executable.write_bytes(b"exe")
            desktop, menu = root / "Desktop", root / "Start Menu"
            def fake_create(link, _target):
                link.parent.mkdir(parents=True, exist_ok=True)
                link.write_bytes(b"lnk")
                return True

            with (patch.object(sys, "platform", "win32"),
                  patch.object(shortcuts, "desktop_directory", return_value=desktop),
                  patch.object(shortcuts, "start_menu_directory", return_value=menu),
                  patch.object(shortcuts, "create_shortcut", side_effect=fake_create) as create):
                results = shortcuts.install_shortcuts(executable)
            self.assertEqual(results, {"desktop": True, "start_menu": True})
            created = {call.args[0] for call in create.call_args_list}
            self.assertEqual(created, {desktop / "EveTech.lnk", menu / "EveTech.lnk"})
            for call in create.call_args_list:
                self.assertEqual(call.args[1], executable)

    def test_install_shortcuts_skips_non_frozen_and_non_windows(self):
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "EveTech.exe"
            executable.write_bytes(b"exe")
            with patch.object(sys, "platform", "linux"):
                self.assertEqual(shortcuts.install_shortcuts(executable), {})
            with patch.object(sys, "platform", "win32"):
                self.assertEqual(shortcuts.install_shortcuts(Path(temp) / "missing.exe"), {})


class InstallShortcutFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def install(self, shortcut_results):
        from evetech.app import offer_standard_install

        with tempfile.TemporaryDirectory() as temp:
            source, destination = Path(temp) / "downloaded", Path(temp) / "Programs" / "EveTech"
            executable = destination / "EveTech.exe"
            with (patch("evetech.app.installation_offer", return_value=(source, destination)),
                  patch("evetech.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes),
                  patch("evetech.app.QProgressDialog"),
                  patch("evetech.app.run_job", side_effect=lambda run, done, failed: done(run())),
                  patch.object(sys, "frozen", True, create=True),
                  patch("evetech.app.install_package", return_value=executable),
                  patch("evetech.app.install_shortcuts", return_value=shortcut_results) as create,
                  patch("evetech.app.start_installed") as launch,
                  patch("evetech.app.QMessageBox.warning") as warning):
                code = offer_standard_install()
        return code, create, launch, warning

    def test_successful_install_creates_shortcuts_before_launching(self):
        code, create, launch, warning = self.install({"desktop": True, "start_menu": True})
        self.assertEqual(code, 0)
        create.assert_called_once()
        self.assertEqual(create.call_args.args[0].name, "EveTech.exe")
        launch.assert_called_once_with(create.call_args.args[0])
        warning.assert_not_called()

    def test_failed_desktop_shortcut_warns_but_still_launches(self):
        code, _create, launch, warning = self.install({"desktop": False, "start_menu": True})
        self.assertEqual(code, 0)
        self.assertIn("桌面快捷方式", warning.call_args.args[1])
        launch.assert_called_once()
