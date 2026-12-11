import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QMessageBox

from evetech import VERSION, install_location
from evetech.app import offer_standard_install


class InstallLocationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "extracted"
        self.destination = self.root / "Programs" / "EveTech"
        self.source.mkdir()
        (self.source / "EveTech.exe").write_bytes(b"exe fixture")
        (self.source / "_internal").mkdir()
        (self.source / "_internal" / "Qt.dll").write_bytes(b"runtime fixture")
        (self.source / "tools").mkdir()
        (self.source / "tools" / "helper.exe").write_bytes(b"helper fixture")
        (self.source / "evetech-package.json").write_text(json.dumps({
            "version": VERSION, "runtime": {"onedir": True},
        }), encoding="utf-8")
        (self.source / "local-data").mkdir()
        (self.source / "local-data" / "evetech.sqlite3").write_bytes(b"user data fixture")
        (self.source / "debug.log").touch()

    def test_frozen_foreground_launch_only_and_no_prompt_at_destination(self):
        with (patch.object(sys, "platform", "win32"), patch.object(sys, "frozen", True, create=True),
              patch.object(sys, "executable", str(self.source / "EveTech.exe")),
              patch.object(sys, "argv", ["EveTech.exe"]),
              patch.object(install_location, "user_programs_directory", return_value=self.destination.parent)):
            self.assertEqual(install_location.installation_offer(), (self.source.resolve(), self.destination))
            for option in ("--smoke-test", "--background"):
                with patch.object(sys, "argv", ["EveTech.exe", option]):
                    self.assertIsNone(install_location.installation_offer())
            with patch.object(sys, "executable", str(self.destination / "EveTech.exe")):
                self.assertIsNone(install_location.installation_offer())
            with patch.object(sys, "frozen", False):
                self.assertIsNone(install_location.installation_offer())

    def test_package_copy_preserves_source_and_omits_local_data(self):
        exe = install_location.install_package(self.source, self.destination)
        self.assertEqual(exe, self.destination / "EveTech.exe")
        self.assertEqual(exe.read_bytes(), b"exe fixture")
        self.assertEqual((self.destination / "_internal" / "Qt.dll").read_bytes(), b"runtime fixture")
        self.assertEqual((self.destination / "tools" / "helper.exe").read_bytes(), b"helper fixture")
        self.assertFalse((self.destination / "local-data").exists())
        self.assertFalse((self.destination / "debug.log").exists())
        self.assertEqual((self.source / "local-data" / "evetech.sqlite3").read_bytes(), b"user data fixture")

    def test_refuses_to_replace_existing_installation(self):
        self.destination.mkdir(parents=True)
        existing = self.destination / "EveTech.exe"
        existing.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            install_location.install_package(self.source, self.destination)
        self.assertEqual(existing.read_bytes(), b"existing")

    def test_failed_copy_leaves_no_partial_installation(self):
        with patch.object(install_location, "_copy_file", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                install_location.install_package(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.destination.parent.iterdir()), [])

    def test_declining_install_never_copies_or_launches(self):
        with (patch("evetech.app.installation_offer", return_value=(self.source, self.destination)),
              patch("evetech.app.QMessageBox.question", return_value=QMessageBox.StandardButton.No) as confirm,
              patch("evetech.app.install_package") as install, patch("evetech.app.start_installed") as launch):
            self.assertIsNone(offer_standard_install())
        self.assertEqual(confirm.call_args.args[-1], QMessageBox.StandardButton.No)
        install.assert_not_called()
        launch.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_confirmed_install_starts_the_new_executable(self):
        with (patch("evetech.app.installation_offer", return_value=(self.source, self.destination)),
              patch("evetech.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes),
              patch("evetech.app.QProgressDialog"),
              patch("evetech.app.run_job", side_effect=lambda run, done, failed: done(run())),
              patch("evetech.app.start_installed") as launch):
            self.assertEqual(offer_standard_install(), 0)
        launch.assert_called_once_with(self.destination / "EveTech.exe")
        self.assertTrue((self.source / "EveTech.exe").is_file())

    def test_denied_install_explains_manual_step_and_does_not_launch(self):
        with (patch("evetech.app.installation_offer", return_value=(self.source, self.destination)),
              patch("evetech.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes),
              patch("evetech.app.QMessageBox.warning") as warning, patch("evetech.app.QProgressDialog"),
              patch("evetech.app.run_job", side_effect=lambda run, done, failed: done(run())),
              patch("evetech.app.install_package", side_effect=PermissionError("denied")),
              patch("evetech.app.start_installed") as launch):
            self.assertEqual(offer_standard_install(), 1)
        self.assertIn(str(self.destination), warning.call_args.args[-1])
        self.assertIn("资源管理器", warning.call_args.args[-1])
        launch.assert_not_called()
