import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication, QEvent, QProcess

from evetech.ai import AIConfig
from evetech.app import create_window, wire_desktop_goose_tray
from evetech.desktop_goose import DEEPSEEK_URL, DesktopGoose, deepseek_token, resolve_goose_folder
from evetech.monitor import PowerPointWatcher
from evetech.storage import Store
from evetech.ui.tray import TrayIcon


class DesktopGooseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QCoreApplication.instance() or QApplication([])

    def test_restore_evetech_motion_does_not_change_other_goose_settings(self):
        from evetech.ui.goose import GoosePage

        settings = {"desktop_goose_enabled": "1", "desktop_goose_stock_stop": "1",
                    "desktop_goose_rest_min_ms": "12500", "desktop_goose_rest_max_ms": "15500",
                    "desktop_goose_brake_ms": "700", "desktop_goose_brake_falloff": "239"}
        changed = Mock()
        page = GoosePage(settings, Mock(return_value=True), changed)
        self.addCleanup(page.deleteLater)
        controller = DesktopGoose(settings, lambda: AIConfig("", ""))
        self.addCleanup(controller.deleteLater)
        self.assertTrue(controller._configuration()["GooseStockStop"])
        page.goose_enabled.setChecked(False)  # Unsaved edit should not be committed.
        self.assertTrue(page.restore_goose_motion())
        changed.assert_called_once()
        self.assertNotIn("desktop_goose_enabled", changed.call_args.args[0])
        config = controller._configuration()
        self.assertTrue(config["Goose"])
        self.assertFalse(config["GooseStockStop"])
        self.assertEqual((config["GooseBrakeMs"], config["GooseBrakeFalloff"],
                          config["GooseRestMinMs"], config["GooseRestMaxMs"]), (1500, 145, 4000, 7000))

    def test_drag_radius_is_independent_of_stop_mode_and_other_edits(self):
        from evetech.ui.goose import GoosePage

        key = "desktop_goose_drag_reach_px"
        settings = {"desktop_goose_stock_stop": "1", "desktop_goose_enabled": "1"}
        save = Mock(return_value=True)
        changed = Mock()
        page = GoosePage(settings, save, changed)
        self.addCleanup(page.deleteLater)
        controller = DesktopGoose(settings, lambda: AIConfig("", ""))
        self.addCleanup(controller.deleteLater)
        self.assertEqual(page.drag_reach.value(), 36)
        page.goose_enabled.setChecked(False)
        page.drag_reach.setValue(43)
        self.assertTrue(page.save_drag_reach())
        save.assert_called_once_with({key: "43"})
        changed.assert_called_once_with({key: "43"})
        self.assertEqual(controller._configuration()["GooseDragReachPx"], 43)
        self.assertTrue(controller._configuration()["GooseStockStop"])
        self.assertTrue(page.restore_goose_motion())
        self.assertEqual(settings[key], "43")
        save.return_value = False
        changed.reset_mock()
        page.drag_reach.setValue(22)
        self.assertFalse(page.save_drag_reach())
        changed.assert_not_called()
        self.assertEqual(settings[key], "43")
        for value, expected in [("17", 18), ("49", 48), ("bad", 36), (None, 36)]:
            settings[key] = value
            self.assertEqual(controller._configuration()["GooseDragReachPx"], expected)

    def test_mod_confirms_motion_and_disconnect_clears_status(self):
        controller = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: AIConfig("", ""))
        self.addCleanup(controller.deleteLater)
        seen = []
        controller.wander_status.connect(seen.append)
        controller._connection = Mock()
        controller._connection.readAll.return_value = (
            b'{"kind":"wander","message":"early"}\n{"kind":"ready"}\n'
            b'{"kind":"wander","message":"EveTech"}\n{"kind":"wander","message":"stock"}\n')
        controller._read_output()
        self.assertEqual(seen, ["EveTech", "stock"])
        controller._close_pipe()
        self.assertEqual(seen[-1], "Mod 尚未连接")

    def test_goose_page_rechecks_availability_and_shows_install_progress(self):
        from evetech.ui.goose import GoosePage

        with TemporaryDirectory() as directory:
            helper = Path(directory) / "EveTechGoose.exe"
            with (patch("evetech.ui.goose.helper_path", return_value=helper),
                  patch("evetech.ui.goose.original_goose_available", return_value=True),
                  patch("evetech.ui.goose.run_job") as job):
                runtime_changed = Mock()
                page = GoosePage({}, Mock(return_value=True), runtime_changed)
                from shiboken6 import delete
                self.addCleanup(delete, page)
                self.assertFalse(page.goose_controls.isEnabled())
                self.assertLess(page.goose_opacity.opacity(), 1)
                if not page.goose_download.isEnabled():
                    self.skipTest("one-click setup requires Windows")
                helper.touch()
                helper.with_name("EveTechGooseMod.dll").touch()
                page.refresh_goose_availability()
                self.assertTrue(page.goose_controls.isEnabled())
                page.download_goose()
                self.assertFalse(page.goose_download.isEnabled())
                self.assertFalse(page.goose_progress.isHidden())
                page.paint_goose_progress("download", 25, 100)
                self.assertEqual((page.goose_progress.value(), page.goose_progress.maximum()), (25, 100))
                self.assertIn("25%", page.goose_status.text())
                page.paint_goose_progress("install", 0, 0)
                self.assertEqual(page.goose_progress.maximum(), 0)
                job.call_args.args[1]((directory, ""))
                # Drain this widget's deferred layout events before other GUI tests.
                QCoreApplication.sendPostedEvents(page, QEvent.Type.LayoutRequest)
                self.assertTrue(page.goose_progress.isHidden())
                self.assertTrue(page.goose_preview.isEnabled())
                self.assertFalse(page.goose_enabled.isChecked())
                self.assertIn("尚未启动", page.goose_status.text())
                page.save_values.assert_called_once_with({"desktop_goose_folder": directory, "desktop_goose_enabled": "0"})
                runtime_changed.assert_not_called()
                helper.unlink()
                page.refresh_goose_availability()
                self.assertFalse(page.goose_preview.isEnabled())
                self.assertTrue(page.goose_download.isEnabled())

    def test_diagnostic_provider_token_is_only_shared_with_official_deepseek(self):
        self.assertEqual(deepseek_token(AIConfig(DEEPSEEK_URL, "model", "example-token")), "example-token")
        self.assertEqual(deepseek_token(AIConfig("https://api.deepseek.com/v1/chat/completions", "m", "t")), "t")
        for url in (
            "https://example.com/chat/completions",
            "https://api.deepseek.com.example.com/chat/completions",
            "https://api.deepseek.com@example.com/chat/completions",
            "http://api.deepseek.com/chat/completions",
            "https://api.deepseek.com/chat/completions?redirect=1",
        ):
            with self.subTest(url=url):
                self.assertEqual(deepseek_token(AIConfig(url, "model", "different-provider-key")), "")

    def test_keyboard_can_be_disabled_without_an_installed_goose(self):
        from evetech.ui.goose import GoosePage
        from shiboken6 import delete

        values = {"touch_keyboard_enabled": "1", "desktop_goose_enabled": "1"}
        saved = Mock(return_value=True)
        changed = Mock()
        with patch("evetech.ui.goose.original_goose_available", return_value=False):
            page = GoosePage(values, saved, changed)
            self.addCleanup(delete, page)
            self.assertFalse(page.goose_controls.isEnabled())
            self.assertTrue(page.touch_keyboard.isEnabled())
            page.touch_keyboard.setChecked(False)
            self.assertTrue(page.save_keyboard())
        saved.assert_called_once_with({"touch_keyboard_enabled": "0"})
        changed.assert_called_once_with({"touch_keyboard_enabled": "0"})
        self.assertEqual(values["touch_keyboard_enabled"], "0")

    def test_keyboard_can_run_with_goose_disabled_and_gets_slideshow_updates(self):
        config = AIConfig(DEEPSEEK_URL, "deepseek-flash", "example-token")
        controller = DesktopGoose({"touch_keyboard_enabled": "1"}, lambda: config, executable=Path("unused"))
        self.addCleanup(controller.deleteLater)
        process = Mock()
        process.state.return_value = QProcess.ProcessState.Running
        controller.process = process
        controller._connection = Mock()
        controller._send = Mock()

        self.assertTrue(controller.active())
        self.assertFalse(controller.ask())
        controller._send_configuration()
        controller.set_slideshow(True)
        controller.set_slideshow(True)
        controller.set_paused(True)
        packets = [call.args[0] for call in controller._send.call_args_list]
        self.assertEqual(len(packets), 3)
        self.assertTrue(all(packet["Keyboard"] and not packet["Goose"] for packet in packets))
        self.assertTrue(all(not packet["Token"] for packet in packets))
        self.assertEqual([packet["Slideshow"] for packet in packets], [False, True, True])
        self.assertTrue(packets[-1]["Paused"])

    def test_goose_folder_resolves_both_levels_of_the_official_archive(self):
        with TemporaryDirectory() as directory:
            outer = Path(directory) / "Desktop Goose v0.31"
            inner = outer / "DesktopGoose v0.31"
            with patch("evetech.desktop_goose.original_goose_available", side_effect=lambda path: path == inner):
                for selected in (directory, outer, inner):
                    self.assertEqual(resolve_goose_folder(selected), str(inner))
                self.assertEqual(resolve_goose_folder(outer / "Assets"), "")

    def test_preview_command_is_sent_only_when_enabled(self):
        settings = {}
        controller = DesktopGoose(settings, lambda: AIConfig("", ""), executable=Path("unused"))
        self.addCleanup(controller.deleteLater)
        self.addCleanup(controller._clear_preview)
        controller._send = Mock()
        controller._ready = True
        controller.preview()
        controller._send.assert_not_called()
        settings["desktop_goose_enabled"] = "1"
        controller.preview(123)
        controller._send.assert_called_once_with({"Action": "preview", "Window": 123})

    def test_preview_reports_a_helper_that_runs_without_answering(self):
        controller = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: AIConfig("", ""))
        self.addCleanup(controller.deleteLater)
        self.addCleanup(controller._clear_preview)
        controller._ready = True
        controller._send = Mock()
        seen = []
        controller.status.connect(seen.append)
        controller.preview(123)
        self.assertIn("请求桌鹅预览", seen[-1])
        self.assertTrue(controller._preview_wait.isActive())
        controller._preview_timeout()
        self.assertIsNone(controller._preview_window)
        self.assertIn("did not answer", seen[-1])

    def test_preview_acknowledgement_ends_the_wait(self):
        controller = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: AIConfig("", ""))
        self.addCleanup(controller.deleteLater)
        self.addCleanup(controller._clear_preview)
        controller.process = Mock()
        controller._connection = Mock()
        controller._connection.readAll.return_value = (
            b'{"kind":"visibility","message":"This is not a preview reply."}\n'
            b'{"kind":"preview","message":"Desktop Goose preview is active."}\n'
        )
        controller._ready = True
        seen = []
        controller.status.connect(seen.append)
        controller.preview(123)
        controller._read_output()
        self.assertEqual(seen[-1], "Desktop Goose preview is active.")
        self.assertFalse(controller._preview_wait.isActive())

    def test_slideshow_signal_does_not_need_a_video_or_window_handle(self):
        watcher = PowerPointWatcher(lambda: "")
        self.addCleanup(watcher.shutdown)
        seen = []
        watcher.slideshow_changed.connect(seen.append)
        source = SimpleNamespace(SlideShowWindows=SimpleNamespace(Count=1))
        self.assertEqual(watcher._inspect_slide_shows(source), 0)
        self.assertEqual(watcher._inspect_slide_shows(source), 0)
        source.SlideShowWindows.Count = 0
        self.assertEqual(watcher._inspect_slide_shows(source), 0)
        self.assertEqual(seen, [True, False])

    def test_debug_switch_is_forwarded_without_starting_a_disabled_pet(self):
        settings = {}
        controller = DesktopGoose(settings, lambda: AIConfig("", ""), executable=Path("unused"))
        self.addCleanup(controller.deleteLater)
        self.assertFalse(controller._configuration()["DebugAlwaysShow"])
        settings["desktop_goose_debug_always_show"] = "1"
        self.assertTrue(controller._configuration()["DebugAlwaysShow"])
        self.assertFalse(controller.active())
        settings["desktop_goose_enabled"] = "1"
        self.assertTrue(controller.active())
        self.assertEqual(controller._configuration()["Token"], "")

    def test_tray_switch_persists_and_syncs_with_desktop_pet_settings(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory))
            store.update_settings({"monitor_enabled": "0", "touch_keyboard_enabled": "1"})
            with (
                patch("evetech.app.cloud.load_cache", return_value={"payload": {}}),
                patch("evetech.app.cloud.cache_fresh", return_value=True),
                patch("evetech.ui.preferences.startup_enabled", return_value=False),
            ):
                window = create_window(directory)
            self.addCleanup(window.deleteLater)
            self.addCleanup(window.watcher.shutdown)
            preferences = window.pages["settings"][0]
            goose_page = window.pages["goose"][0]
            goose = DesktopGoose(window.settings_values, preferences.config, window, executable=Path("unused"))
            window.desktop_goose = goose
            open_settings = Mock()
            window.tray = TrayIcon(window, window.watcher, Mock(), goose, open_settings)
            wire_desktop_goose_tray(window, goose_page, goose, open_settings)
            action = window.tray.goose_enabled_action
            self.assertIn(action, window.tray.contextMenu().actions())
            self.assertFalse(action.isChecked())

            action.trigger()
            open_settings.assert_called_once()
            self.assertFalse(action.isChecked())
            self.assertNotIn("desktop_goose_enabled", store.settings())

            with patch("evetech.app.original_goose_available", return_value=True), patch.object(goose, "refresh") as refresh:
                action.trigger()
                self.assertTrue(action.isChecked())
                self.assertTrue(goose_page.goose_enabled.isChecked())
                self.assertEqual(store.settings()["desktop_goose_enabled"], "1")
                refresh.assert_called_once()

                action.trigger()
                self.assertFalse(action.isChecked())
                self.assertFalse(goose_page.goose_enabled.isChecked())
                self.assertEqual(store.settings()["desktop_goose_enabled"], "0")
                self.assertEqual(store.settings()["touch_keyboard_enabled"], "1")
                self.assertEqual(refresh.call_count, 2)

                goose_page.goose_enabled.setChecked(True)
                with patch("evetech.ui.goose.original_goose_available", return_value=True):
                    goose_page.save()
                self.assertTrue(action.isChecked())
                self.assertEqual(store.settings()["desktop_goose_enabled"], "1")

                with (
                    patch.object(window, "save_settings", return_value=False),
                    patch.object(window.tray, "showMessage") as message,
                ):
                    action.trigger()
                    self.assertTrue(action.isChecked())
                    self.assertTrue(goose.goose_enabled())
                    message.assert_called_once()
