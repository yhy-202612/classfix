import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QMessageBox

from evetech.ui.wallpaper import WallpaperPage

from evetech import wallpaper


class WallpaperTests(unittest.TestCase):
    def test_wallpaper_page_installs_and_retries_only_with_confirmation(self):
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                controls = SimpleNamespace(aurora_apply=Mock(), lively_open=Mock(), bing_open=Mock(),
                                           wallpaper_status=Mock())
                operation = Mock(side_effect=[wallpaper.WallpaperDependencyMissing("lively"), "applied"])
                decision = QMessageBox.StandardButton.Yes if accepted else QMessageBox.StandardButton.No
                with (patch("evetech.ui.wallpaper.run_job", side_effect=lambda job, done, failed: done(job())),
                      patch("evetech.ui.wallpaper.QMessageBox.question", return_value=decision) as confirm,
                      patch.object(wallpaper, "install_wallpaper_dependency") as install):
                    WallpaperPage.run_wallpaper(controls, operation)
                confirm.assert_called_once()
                controls.aurora_apply.setEnabled.assert_called_with(True)
                self.assertEqual(operation.call_count, 2 if accepted else 1)
                if accepted:
                    install.assert_called_once_with("lively")
                    controls.wallpaper_status.setText.assert_called_with("applied")
                else:
                    install.assert_not_called()

    def test_wallpaper_page_does_not_install_for_other_errors(self):
        controls = SimpleNamespace(aurora_apply=Mock(), lively_open=Mock(), bing_open=Mock(), wallpaper_status=Mock())
        operation = Mock(side_effect=wallpaper.WallpaperError("asset unavailable"))
        with (patch("evetech.ui.wallpaper.run_job", side_effect=lambda job, done, failed: done(job())),
              patch("evetech.ui.wallpaper.QMessageBox.question") as confirm,
              patch.object(wallpaper, "install_wallpaper_dependency") as install):
            WallpaperPage.run_wallpaper(controls, operation)
        confirm.assert_not_called()
        install.assert_not_called()
        controls.wallpaper_status.setText.assert_called_with("asset unavailable")

    def test_dependency_installer_uses_exact_winget_package(self):
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            winget = local / "Microsoft" / "WindowsApps" / "winget.exe"
            winget.parent.mkdir(parents=True)
            winget.touch()
            with (patch.object(wallpaper, "_windows_user_data", return_value=local),
                  patch.object(wallpaper.subprocess, "CREATE_NO_WINDOW", 0, create=True),
                  patch.object(wallpaper.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run):
                wallpaper.install_wallpaper_dependency("bing")
            self.assertEqual(run.call_args.args[0][:8],
                             [str(winget), "install", "--id", "Microsoft.BingWallpaper", "--exact",
                              "--source", "winget", "--interactive"])

    def test_exports_offline_package(self):
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "极光.zip"
            wallpaper.export_aurora(destination)
            with zipfile.ZipFile(destination) as package:
                self.assertIsNone(package.testzip())
                self.assertEqual(set(package.namelist()), set(wallpaper.FILES))
                manifest = json.loads(package.read("LivelyInfo.json"))
                self.assertIn(manifest["FileName"], package.namelist())

    def test_applies_from_custom_library_then_reuses_project(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            library = data / "Custom Library"
            (data / "Settings.json").write_text(json.dumps({"WallpaperDir": str(library)}), encoding="utf-8")

            def launch(exe, command, flag, path):
                self.assertEqual(exe, data / "Lively.exe")
                self.assertEqual((command, flag), ("setwp", "--file"))
                self.assertEqual(path.parent, library / "wallpapers")
                self.assertTrue((path / "emission.js").is_file())
                (data / "WallpaperLayout.json").write_text(
                    json.dumps([{"LivelyInfoPath": str(path)}]), encoding="utf-8")

            with patch.object(wallpaper, "_lively_host", return_value=(data / "Lively.exe", data)), \
                 patch.object(wallpaper, "_launch", side_effect=launch):
                self.assertIn("已选用", wallpaper.apply_aurora())
                self.assertIn("已选用", wallpaper.apply_aurora())
            self.assertEqual(len(list((library / "wallpapers").iterdir())), 1)

    def test_launches_bing_from_official_desktop_install_location(self):
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            exe = local / "Microsoft" / "BingWallpaperApp" / "BingWallpaperApp.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            with patch.object(wallpaper, "_windows_user_data", return_value=local), \
                 patch.object(wallpaper.psutil, "process_iter", return_value=[]), \
                 patch.object(wallpaper, "_launch") as launch:
                self.assertIn("已启动", wallpaper.launch_bing())
            launch.assert_called_once_with(exe)


if __name__ == "__main__":
    unittest.main()
