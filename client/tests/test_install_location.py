import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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

    def seed_install(self, version, content=b"installed exe"):
        self.destination.mkdir(parents=True, exist_ok=True)
        (self.destination / "EveTech.exe").write_bytes(content)
        if version is not None:
            (self.destination / "evetech-package.json").write_text(
                json.dumps({"version": version, "runtime": {"onedir": True}}), encoding="utf-8")

    def existing_install(self, version, choose_label, install_result=None):
        holder = {}

        class FakeMessageBox:
            Icon = QMessageBox.Icon
            ButtonRole = QMessageBox.ButtonRole
            StandardButton = QMessageBox.StandardButton
            question_response = QMessageBox.StandardButton.Yes
            labels = []
            warnings = []

            @classmethod
            def question(cls, *args, **kwargs):
                return cls.question_response

            @classmethod
            def warning(cls, *args, **kwargs):
                cls.warnings.append(args)

            def __init__(self, *args, **kwargs):
                self.buttons = []
                self.informative = ""
                holder["dialog"] = self

            def setInformativeText(self, text):
                self.informative = text

            def addButton(self, *args, **kwargs):
                line = args[0] if args and isinstance(args[0], str) else str(args[0])
                button = SimpleNamespace(label=line)
                self.buttons.append(button)
                type(self).labels.append(line)
                return button

            def setDefaultButton(self, *args):
                pass

            def setEscapeButton(self, *args):
                pass

            def exec(self):
                self.chosen = next((item for item in self.buttons
                                    if item.label.startswith(choose_label)), self.buttons[-1])

            def clickedButton(self):
                return self.chosen

        self.seed_install(version)
        with (patch("evetech.app.installation_offer", return_value=(self.source, self.destination)),
              patch("evetech.app.QMessageBox", FakeMessageBox),
              patch("evetech.app._install_with_progress",
                    return_value=install_result or (self.destination / "EveTech.exe", "")) as install,
              patch("evetech.app.install_shortcuts", return_value={}) as shortcuts,
              patch("evetech.app.start_installed") as launch):
            result = offer_standard_install()
        holder["dialog"].warnings = FakeMessageBox.warnings
        return result, install, shortcuts, launch, holder["dialog"], FakeMessageBox.labels

    def test_existing_install_can_be_opened(self):
        result, install, _shortcuts, launch, dialog, labels = self.existing_install("1.0.0", "打开已安装")
        self.assertEqual(result, 0)
        launch.assert_called_once_with(self.destination / "EveTech.exe")
        install.assert_not_called()
        self.assertIn("重装为当前版本 %s" % VERSION, labels)
        self.assertIn("1.0.0", dialog.informative)

    def test_newer_current_version_can_reinstall_and_keep_backup_note(self):
        result, install, _shortcuts, launch, dialog, labels = self.existing_install("1.0.0", "重装为当前版本")
        self.assertEqual(result, 0)
        install.assert_called_once()
        self.assertTrue(install.call_args.kwargs["replace"])
        launch.assert_called_once_with(self.destination / "EveTech.exe")
        self.assertIn("备份", dialog.informative)

    def test_same_or_newer_install_never_offers_downgrade(self):
        for version in (VERSION, "9.9.9"):
            with self.subTest(version=version):
                FakeLabels = []
                result, install, _shortcuts, launch, dialog, labels = self.existing_install(version, "打开已安装")
                self.assertEqual(result, 0)
                install.assert_not_called()
                self.assertFalse(any("重装为当前版本" in line for line in labels))
                self.assertIn("不会降级", dialog.informative)

    def test_unknown_installed_version_does_not_offer_overwrite(self):
        result, install, _shortcuts, _launch, dialog, labels = self.existing_install(None, "打开已安装")
        self.assertEqual(result, 0)
        install.assert_not_called()
        self.assertFalse(any("重装为当前版本" in line for line in labels))
        self.assertIn("无法确认已安装版本", dialog.informative)

    def test_continuing_with_current_copy_skips_install_and_launch(self):
        with (patch("evetech.app.installation_offer", return_value=(self.source, self.destination)),
              patch("evetech.app.QMessageBox") as box,
              patch("evetech.app.install_package") as install,
              patch("evetech.app.start_installed") as launch):
            self.seed_install("1.0.0")
            box.return_value.clickedButton.return_value = object()
            self.assertIsNone(offer_standard_install())
        install.assert_not_called()
        launch.assert_not_called()

    def test_failed_reinstall_reports_restored_install(self):
        result, install, _shortcuts, launch, dialog, _labels = self.existing_install(
            "1.0.0", "重装为当前版本", install_result=(None, "denied"))
        self.assertIsNone(result)
        install.assert_called_once()
        launch.assert_not_called()
        self.assertEqual(len(dialog.warnings), 1)
        self.assertIn("恢复原安装", dialog.warnings[0][1])
        self.assertIn("denied", dialog.warnings[0][2])

    def test_replace_installation_keeps_previous_program_as_backup(self):
        self.seed_install("1.0.0", b"old program")
        executable, backup = install_location.replace_installation(self.source, self.destination)
        self.assertEqual(executable, self.destination / "EveTech.exe")
        self.assertEqual(executable.read_bytes(), b"exe fixture")
        self.assertTrue(backup.is_dir())
        self.assertEqual((backup / "EveTech.exe").read_bytes(), b"old program")
        self.assertEqual((self.source / "EveTech.exe").read_bytes(), b"exe fixture")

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
              patch.object(sys, "frozen", True, create=True),
              patch("evetech.app.install_shortcuts", return_value={"desktop": True, "start_menu": True}) as shortcuts,
              patch("evetech.app.start_installed") as launch):
            self.assertEqual(offer_standard_install(), 0)
        shortcuts.assert_called_once_with(self.destination / "EveTech.exe")
        launch.assert_called_once_with(self.destination / "EveTech.exe")
        self.assertTrue((self.source / "EveTech.exe").is_file())

    def test_install_flow_never_creates_shortcuts_outside_the_installed_app(self):
        with (patch("evetech.app.installation_offer", return_value=(self.source, self.destination)),
              patch("evetech.app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes),
              patch("evetech.app.QProgressDialog"),
              patch("evetech.app.run_job", side_effect=lambda run, done, failed: done(run())),
              patch.object(sys, "frozen", False, create=True),
              patch("evetech.app.install_shortcuts") as shortcuts,
              patch("evetech.app.start_installed")):
            self.assertEqual(offer_standard_install(), 0)
        shortcuts.assert_not_called()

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
