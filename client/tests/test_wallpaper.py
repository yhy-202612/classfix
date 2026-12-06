import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from evetech import wallpaper


class WallpaperTests(unittest.TestCase):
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
