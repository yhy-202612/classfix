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
                      patch("evetech.ui.wallpaper.install_lively_dialog",
                            side_effect=lambda page, done: done("")) as install):
                    WallpaperPage.run_wallpaper(controls, operation)
                confirm.assert_called_once()
                controls.aurora_apply.setEnabled.assert_called_with(True)
                self.assertEqual(operation.call_count, 2 if accepted else 1)
                if accepted:
                    install.assert_called_once()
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



class WallpaperManagerTests(unittest.TestCase):
    """1.9.11: the module manages several wallpapers and their host apps."""

    def test_dependency_state_reports_install_and_running(self):
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            exe = local / "Lively Wallpaper" / "Lively.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            with patch.object(wallpaper, "_windows_user_data", return_value=local), \
                 patch.object(wallpaper, "lively_executable", return_value=exe), \
                 patch.object(wallpaper, "_running_lively", return_value=(True, None)), \
                 patch.object(wallpaper, "_bing_store_installed", return_value=False):
                state = wallpaper.dependency_state("lively")
            self.assertEqual((state["installed"], state["running"], state["path"]),
                             (True, True, exe))

    def test_running_lively_uses_its_path_instead_of_stale_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "自定义 安装" / "Lively.exe"
            exe.parent.mkdir()
            exe.touch()
            process = Mock(pid=302, info={"name": "LIVELY.EXE"})
            process.exe.return_value = str(exe)
            process.username.return_value = "test"
            with (patch.object(wallpaper, "_windows_user_data", return_value=root),
                  patch.object(wallpaper, "_session_id", return_value=2),
                  patch.object(wallpaper.psutil, "Process", return_value=process),
                  patch.object(wallpaper.psutil, "process_iter", return_value=[process]),
                  patch.object(wallpaper, "lively_executable") as registry,
                  patch.object(wallpaper, "_launch") as launch):
                state = wallpaper.dependency_state("lively")
                self.assertTrue(state["installed"] and state["running"])
                self.assertEqual(state["path"], exe)
                wallpaper.set_lively_playback(False)
                launch.assert_called_once_with(exe, "app", "--play", "false")
                registry.assert_not_called()

    def test_other_sessions_and_users_are_ignored(self):
        other = Mock(pid=1, info={"name": "lively.exe"})
        foreign = Mock(pid=2, info={"name": "Lively.exe"})
        foreign.username.return_value = "different"
        with (patch.object(wallpaper, "_session_id", side_effect=[3, 2, 2, 2]),
              patch.object(wallpaper.psutil, "Process", return_value=Mock(username=lambda: "local")),
              patch.object(wallpaper.psutil, "process_iter", return_value=[other, foreign])):
            self.assertEqual(wallpaper._running_lively(), (False, None))
        other.exe.assert_not_called()
        foreign.exe.assert_not_called()

    def test_denied_exe_path_never_requests_a_download(self):
        process = Mock(pid=302, info={"name": "Lively.exe"})
        process.username.return_value = "local"
        process.exe.side_effect = wallpaper.psutil.AccessDenied(302)
        with (patch.object(wallpaper, "_windows_user_data", return_value=Path("local")),
              patch.object(wallpaper.psutil, "process_iter", return_value=[process]),
              patch.object(wallpaper, "_session_id", return_value=1),
              patch.object(wallpaper.psutil, "Process", return_value=process),
              patch.object(wallpaper, "lively_executable", return_value=None),
              patch.object(wallpaper, "_lively_store_installed", return_value=False)):
            state = wallpaper.dependency_state("lively")
            self.assertTrue(state["installed"] and state["running"])
            self.assertFalse(state["available"])
            with self.assertRaisesRegex(wallpaper.WallpaperError, "权限"):
                wallpaper.open_lively()

    def test_install_only_when_genuinely_missing(self):
        with (patch.object(wallpaper, "_windows_user_data", return_value=Path("local")),
              patch.object(wallpaper, "lively_executable", return_value=None),
              patch.object(wallpaper, "_lively_store_installed", return_value=False)):
            with patch.object(wallpaper.psutil, "process_iter", side_effect=OSError):
                with self.assertRaisesRegex(wallpaper.WallpaperError, "无法检查"):
                    wallpaper.open_lively()
            with patch.object(wallpaper.psutil, "process_iter", return_value=[]):
                with self.assertRaises(wallpaper.WallpaperDependencyMissing):
                    wallpaper.open_lively()

    def test_store_uses_registered_app_and_its_own_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp)
            exe = (local / "WindowsApps" /
                   "12030rocksdanister.LivelyWallpaper_2.2.1.0_x64__97hta09mmv6hy" / "Build" / "Lively.exe")
            data = local / "Packages" / wallpaper.LIVELY_FAMILY / "LocalCache" / "Local" / "Lively Wallpaper"
            data.mkdir(parents=True)
            for process in ((False, None), (True, exe)):
                with (self.subTest(process=process),
                      patch.object(wallpaper, "_windows_user_data", return_value=local),
                      patch.object(wallpaper, "_running_lively", return_value=process),
                      patch.object(wallpaper, "lively_executable", return_value=None),
                      patch.object(wallpaper, "_lively_store_installed", return_value=True),
                      patch.object(wallpaper, "_activate_store_lively") as activate,
                      patch.object(wallpaper.subprocess, "Popen") as launch):
                    self.assertTrue(wallpaper.dependency_state("lively")["installed"])
                    self.assertEqual(wallpaper._lively_host(), (wallpaper.LIVELY_APP_ID, data))
                    wallpaper.open_lively()
                    activate.assert_called_once_with(("app", "--showApp", "true"))
                    launch.assert_not_called()
            settings = data / "Settings.json"
            for configured, expected in ((local / "Lively Wallpaper" / "Library", data / "Library"),
                                         (local / "custom", local / "custom")):
                settings.write_text(json.dumps({"WallpaperDir": str(configured)}), encoding="utf-8")
                self.assertEqual(wallpaper.lively_library(data), expected / "wallpapers")
                folder = expected / "wallpapers" / "中文 壁纸"
                folder.mkdir(parents=True)
                (folder / "LivelyInfo.json").write_text("{}", encoding="utf-8")
                with patch.object(wallpaper, "_activate_store_lively") as activate:
                    wallpaper.apply_lively_wallpaper(folder, host=(wallpaper.LIVELY_APP_ID, data))
                activate.assert_called_once_with(("setwp", "--file", configured / "wallpapers" / "中文 壁纸"))

    def test_bing_registry_fast_path_avoids_powershell(self):
        class Key:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        names = ["Microsoft.UI.Xaml.2.0_2.1810.18004.0_x64__8wekyb3d8bbwe",
                 "Microsoft.BingWallpaper_8wekyb3d8bbwe"]
        fake = SimpleNamespace(
            HKEY_CURRENT_USER=1, HKEY_LOCAL_MACHINE=2, KEY_READ=4,
            KEY_WOW64_64KEY=8, KEY_WOW64_32KEY=16,
        )

        def open_key(hive, path, reserved, access):
            if hive == fake.HKEY_CURRENT_USER:
                return Key()
            raise OSError

        def enum_key(_key, index):
            if index < len(names):
                return names[index]
            raise OSError

        fake.OpenKey = open_key
        fake.EnumKey = enum_key
        with patch.object(wallpaper, "winreg", fake), \
             patch.object(wallpaper.sys, "platform", "win32"), \
             patch.object(wallpaper.subprocess, "run") as run:
            self.assertTrue(wallpaper._bing_store_installed())
            run.assert_not_called()

    def test_dependency_state_survives_missing_windows_session(self):
        with patch.object(wallpaper, "_windows_user_data", side_effect=wallpaper.WallpaperError("no session")), \
             patch.object(wallpaper, "_bing_store_installed", return_value=False):
            lively = wallpaper.dependency_state("lively")
            bing = wallpaper.dependency_state("bing")
        self.assertFalse(lively["installed"] or lively["running"] or bing["installed"])

    def test_library_lists_only_real_lively_wallpapers(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            library = data / "Library" / "wallpapers"
            good = library / "Aurora"
            good.mkdir(parents=True)
            (good / "LivelyInfo.json").write_text(json.dumps({"Title": "极光", "Type": "web"}), encoding="utf-8")
            (library / "not-a-wallpaper").mkdir()
            with patch.object(wallpaper, "_lively_host", return_value=(data / "Lively.exe", data)):
                items = wallpaper.lively_wallpapers()
        self.assertEqual([(item["name"], item["type"]) for item in items], [("极光", "web")])

    def test_apply_sends_a_library_wallpaper_to_lively(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            folder = data / "Library" / "wallpapers" / "Mine"
            folder.mkdir(parents=True)
            (folder / "LivelyInfo.json").write_text("{}", encoding="utf-8")
            with patch.object(wallpaper, "_lively_host", return_value=(data / "Lively.exe", data)), \
                 patch.object(wallpaper, "_launch") as launch:
                self.assertIn("Mine", wallpaper.apply_lively_wallpaper(folder))
                launch.assert_called_once_with(data / "Lively.exe", "setwp", "--file", folder)

    def test_apply_rejects_folder_without_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(wallpaper, "_lively_host", return_value=(Path(temp) / "Lively.exe", Path(temp))):
                with self.assertRaises(wallpaper.WallpaperError):
                    wallpaper.apply_lively_wallpaper(Path(temp) / "empty")

    def test_pause_and_resume_use_play_flag(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            calls = []
            with patch.object(wallpaper, "_lively_host", return_value=(data / "Lively.exe", data)), \
                 patch.object(wallpaper, "_launch", side_effect=lambda *args: calls.append(args)):
                self.assertIn("暂停", wallpaper.set_lively_playback(False))
                self.assertIn("恢复", wallpaper.set_lively_playback(True))
        self.assertEqual([call[-1] for call in calls], ["false", "true"])

    def test_uninstall_uses_exact_winget_package(self):
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            winget = local / "Microsoft" / "WindowsApps" / "winget.exe"
            winget.parent.mkdir(parents=True)
            winget.touch()
            with (patch.object(wallpaper, "_windows_user_data", return_value=local),
                  patch.object(wallpaper.subprocess, "CREATE_NO_WINDOW", 0, create=True),
                  patch.object(wallpaper.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run):
                self.assertIn("已请求卸载", wallpaper.uninstall_wallpaper_dependency("lively"))
            self.assertEqual(run.call_args.args[0][:6],
                             [str(winget), "uninstall", "--id", "rocksdanister.LivelyWallpaper",
                              "--exact", "--source"])

    def test_uninstall_failure_explains_manual_path(self):
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            (local / "Microsoft" / "WindowsApps").mkdir(parents=True)
            (local / "Microsoft" / "WindowsApps" / "winget.exe").touch()
            with (patch.object(wallpaper, "_windows_user_data", return_value=local),
                  patch.object(wallpaper.subprocess, "CREATE_NO_WINDOW", 0, create=True),
                  patch.object(wallpaper.subprocess, "run", return_value=SimpleNamespace(returncode=1))):
                with self.assertRaises(wallpaper.WallpaperError) as raised:
                    wallpaper.uninstall_wallpaper_dependency("bing")
        self.assertIn("设置 → 应用", str(raised.exception))

    def test_quit_bing_reports_when_not_running(self):
        with patch.object(wallpaper, "_process_running", return_value=False):
            self.assertIn("没有在运行", wallpaper.quit_bing())



class WallpaperPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def page(self, defer=False):
        from shiboken6 import delete
        states = {
            "lively": {"key": "lively", "name": "Lively Wallpaper", "installed": True,
                       "running": False, "path": None},
            "bing": {"key": "bing", "name": "Bing 壁纸", "installed": False,
                     "running": False, "path": None},
        }
        with patch.object(wallpaper, "dependency_state", side_effect=lambda key: states[key]), \
             patch.object(wallpaper, "lively_wallpapers",
                          return_value=[{"name": "我的壁纸", "path": Path("C:/wallpapers/mine"), "type": "web"}]):
            page = WallpaperPage({}, lambda values: True, defer_load=defer)
        self.addCleanup(delete, page)
        return page

    def test_unreadable_active_host_hides_installer_and_blocks_stale_click(self):
        page = self.page()
        state = dict(page.states["lively"], running=True, installed=True, available=False)
        bing = page.states["bing"]
        with (patch.object(wallpaper, "dependency_state", side_effect=lambda k: state if k == "lively" else bing),
              patch.object(wallpaper, "lively_wallpapers", return_value=[]),
              patch("evetech.ui.wallpaper.QMessageBox.question") as question):
            page.install_host("lively")
        question.assert_not_called()
        label, install, open_button, uninstall = page.host_rows["lively"]
        self.assertIn("无法读取路径", label.text())
        self.assertTrue(install.isHidden() and uninstall.isHidden())
        self.assertFalse(open_button.isEnabled())

    def test_page_lists_wallpapers_and_hosts(self):
        page = self.page()
        self.assertEqual(page.heading, "壁纸管理")
        self.assertIn("Lively Wallpaper · 已安装", page.summary.text())
        self.assertIn("Bing 壁纸 · 未安装", page.summary.text())
        self.assertEqual(page.wallpaper_stack.count(), 2)  # Uninstalled Bing belongs under software.
        self.assertEqual(page.grid.count(), 0)
        page.set_view_mode("preview", persist=False)
        self.assertEqual(page.grid.count(), 2)
        self.assertEqual(page.grid.getItemPosition(0), (0, 0, 1, 1))
        self.assertEqual(page.grid.getItemPosition(1), (0, 1, 1, 1))
        self.assertEqual(page.preview_mode.accessibleName(), "预览模式")
        self.assertEqual(page.grid.count(), 2)
        state, install, open_button, uninstall = page.host_rows["lively"]
        self.assertEqual(state.text(), "已安装")
        self.assertTrue(install.isHidden())
        self.assertFalse(uninstall.isHidden())
        bing_state, bing_install, bing_open, bing_uninstall = page.host_rows["bing"]
        self.assertEqual(bing_state.text(), "未安装")
        self.assertFalse(bing_install.isHidden())
        self.assertFalse(bing_open.isEnabled())

    def test_preview_grid_is_built_only_when_preview_mode_opens(self):
        page = self.page()
        self.assertEqual(page.grid.count(), 0)
        self.assertTrue(page.grid_dirty)
        page.set_view_mode("preview", persist=False)
        self.assertEqual(page.grid.count(), 2)
        self.assertTrue(page.wallpaper_tiles)
        self.assertTrue(page.wallpaper_tiles[0]._preview_loaded)

    def test_deferred_page_loads_on_first_open(self):
        page = self.page(defer=True)
        self.assertFalse(page.loaded)
        self.assertEqual(page.wallpaper_stack.count(), 0)
        states = {"lively": {"key": "lively", "name": "Lively Wallpaper", "installed": False,
                             "running": False, "path": None},
                  "bing": {"key": "bing", "name": "Bing 壁纸", "installed": False,
                           "running": False, "path": None}}
        with patch.object(wallpaper, "dependency_state", side_effect=lambda key: states[key]), \
             patch.object(wallpaper, "lively_wallpapers", return_value=[]):
            page.refresh_on_open()
        self.assertTrue(page.loaded)
        self.assertEqual(page.wallpaper_stack.count(), 1)

    def test_add_local_wallpaper_retries_after_lively_install(self):
        page = self.page()
        selected = "C:/wallpapers/selected"
        with (patch("evetech.ui.wallpaper.QFileDialog.getExistingDirectory", return_value=selected),
              patch("evetech.ui.wallpaper.run_job", side_effect=lambda job, done, failed: done(job())),
              patch("evetech.ui.wallpaper.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes),
              patch("evetech.ui.wallpaper.install_lively_dialog", side_effect=lambda page, done: done("")),
              patch.object(wallpaper, "apply_lively_wallpaper",
                           side_effect=[wallpaper.WallpaperDependencyMissing("lively"), "applied"]) as apply,
              patch.object(page, "refresh")):
            page.add_wallpaper()
        self.assertEqual([call.args for call in apply.call_args_list], [(selected,), (selected,)])
        self.assertEqual(page.wallpaper_status.text(), "applied")

    def test_missing_catalog_clears_previous_gallery(self):
        page = self.page()
        page.source = "lively"
        with patch.object(page, "fetch_cover"):
            page.refresh_gallery()
        self.assertGreater(len(page.online_tiles), 0)
        page.source = "eso"
        page.scenes = []
        page.refresh_gallery()
        self.assertEqual(page.catalog_grid.count(), 0)
        self.assertEqual(page.online_tiles, [])
        self.assertFalse(page.next.isEnabled())
        self.assertFalse(page.prev.isEnabled())

    def test_install_confirmation_installs_and_refreshes(self):
        page = self.page()
        with patch("evetech.ui.wallpaper.run_job",
                   side_effect=lambda job, done, failed: done(job())), \
             patch("evetech.ui.wallpaper.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Yes), \
             patch.object(wallpaper, "install_wallpaper_dependency") as install, \
             patch.object(page, "refresh") as refresh:
            page.install_host("bing")
        install.assert_called_once_with("bing")
        refresh.assert_called_once()

    def test_cancelled_install_does_nothing(self):
        page = self.page()
        with patch("evetech.ui.wallpaper.run_job") as job, \
             patch("evetech.ui.wallpaper.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.No), \
             patch.object(wallpaper, "install_wallpaper_dependency") as install:
            page.install_host("lively")
        job.assert_not_called()
        install.assert_not_called()

    def test_uninstall_requires_confirmation(self):
        page = self.page()
        with patch("evetech.ui.wallpaper.run_job",
                   side_effect=lambda job, done, failed: done(job())), \
             patch("evetech.ui.wallpaper.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Yes), \
             patch.object(wallpaper, "uninstall_wallpaper_dependency",
                          return_value="已请求卸载") as uninstall, \
             patch.object(page, "refresh"):
            page.uninstall_host("lively")
        uninstall.assert_called_once_with("lively")


if __name__ == "__main__":
    unittest.main()
