"""Navigation, shared settings and small-window regressions (Qt offscreen)."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QWidget

from evetech.app import create_window
from evetech.storage import Store
from evetech.ui.glass import glass_enabled
from evetech.ui.theme_transition import SweepBridge, ThemeTransition
from evetech.ui.web_controls import SettingsBridge
from evetech.ui.workspace import Workspace


def _flatten(block):
    yield block
    for child in block.get("children") or ():
        yield from _flatten(child)


class GlassWorkspaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = Store(root)
        self.enterContext(patch("evetech.app.cloud.load_cache",
                                return_value={"fetched": time.time(), "payload": {}}))
        self.enterContext(patch("evetech.ui.preferences.load_settings_controls", return_value=(None, None)))
        self.window = create_window(root)
        self.addCleanup(self.window.close)
        self.window.resize(810, 580)
        self.window.show()
        self.app.processEvents()
        self.page = self.window.pages["settings"][0]

    def test_popup_seconds_persist_in_both_modes_and_reject_bad_values(self):
        import json
        from evetech.ui.weblayer import JsApi
        from evetech.ui.overlay import popup_seconds

        p = self.page
        bridge = SettingsBridge(p, p)
        bridge.watch()
        api = JsApi(bridge)
        self.assertEqual(p.popup_seconds.value(), 12)
        for seconds in [1, 60, 25, 0, 61]:
            args = [25, True, True, "", p.startup.isChecked(), seconds]
            self.assertEqual(api.invoke("saveMonitor", json.dumps(args)), {"ok": 1 <= seconds <= 60})
        self.assertEqual(p.popup_seconds.value(), 25)
        self.assertEqual(popup_seconds(self.window.settings_values), 25)
        self.assertEqual(self.store.settings()["error_popup_seconds"], "25")
        with patch("evetech.ui.preferences.set_startup", return_value=True):
            p.popup_seconds.setValue(9)
            self.assertTrue(p.save())
        self.assertEqual(popup_seconds(self.store.settings()), 9)
        self.assertEqual(popup_seconds(self.window.settings_values), 9)
        for bad in ("", "3.2", "NaN", "-1", "61", None):
            self.assertEqual(popup_seconds({"error_popup_seconds": bad}), 12)

    def test_native_deck_keeps_edits_and_does_not_scroll_the_shell(self):
        p = self.page
        self.assertEqual(list(p.buttons), ["appearance", "monitor", "ai", "updates"])
        p.open_section("ai")
        p.model.setText("draft-model")
        for section in ("updates", "monitor", "appearance", "ai"):
            p.open_section(section)
        self.assertTrue(p.sections.previous.isVisible())
        finished = QSignalSpy(p.sections.slide.finished)
        self.assertTrue(finished.wait(2000))
        self.assertIs(p.sections.currentWidget(), p.section_widgets["ai"])
        self.assertEqual(p.model.text(), "draft-model")
        self.assertTrue(p.buttons["ai"].isChecked())
        self.assertIsNone(p.sections.previous)
        self.assertEqual(self.window.pages["settings"][1].verticalScrollBar().value(), 0)

    def test_swapping_routes_during_slide_and_resize_resets_the_offset(self):
        for route in ("video", "modules", "history", "audio", "settings"):
            self.window.navigate(route)
            QTest.qWait(20)
        self.window.resize(1040, 690)
        self.app.processEvents()
        self.assertEqual(self.window.stack.currentWidget().pos(), QPoint(0, 0))
        self.assertIsNone(self.window.stack.previous)
        self.assertEqual(sum(self.window.stack.widget(i).isVisible() for i in range(self.window.stack.count())), 1)

    def test_theme_sweep_is_disabled_without_a_bundled_engine(self):
        # The glass layer now uses the system WebView2, so the Chromium sweep
        # overlay is gone and appearance changes apply instantly.
        sweep = ThemeTransition(self.window, Path("sweep.html"))
        applied = []
        self.assertFalse(sweep.start(self.window.mapToGlobal(QPoint(50, 50)),
                                     lambda: applied.append(True)))
        self.assertFalse(sweep.active)
        self.assertEqual(applied, [])

    def test_active_workspace_only_accepts_live_buttons(self):
        # The WebEngine surface, not the native controller stack, is visible.
        self.window.surfaces.widget(0).hide()
        view = Workspace(self.window, lambda *_: None)
        self.window.navigate("aid")
        state = view.snapshot()
        self.assertEqual([item["value"] for item in state["header"]],
                         ["settings", "modules", "home", "history"])
        enter = next(iter(view.targets))
        self.assertFalse(view.perform("settings", enter, "press", ""))
        self.assertTrue(view.perform("aid", enter, "press", ""))
        self.assertFalse(view.perform("aid", enter, "press", ""))
        self.assertEqual(self.window.current_key, "video")
        self.assertEqual(view.snapshot()["page"]["stage"], 1)
        expired = next(iter(view.targets))
        self.window.pages["video"][0].set_stage(0)
        self.assertFalse(view.perform("video", expired, "press", ""))
        view.snapshot()
        video = self.window.pages["video"][0]
        combo = video.video_mode._workspace_key
        self.assertFalse(view.perform("video", combo, "select", "-1"))
        self.assertTrue(view.perform("video", combo, "select", "1"))
        self.assertEqual(video.video_mode.currentIndex(), 1)

    def test_header_crossing_uses_real_pages_without_activating_them(self):
        view = Workspace(self.window, lambda *_: None)
        self.window.navigate("settings")
        view.snapshot()
        home = self.window.pages["home"][0]
        modules = self.window.pages["modules"][0]
        with patch.object(home, "refresh_on_open") as refresh:
            self.window.navigate("history")
            snapshot = view.snapshot()
            self.assertEqual(list(snapshot["crossing"]), ["modules", "home"])
            self.assertIn("自定义分页", repr(snapshot["crossing"]["modules"]))
            self.assertEqual(snapshot["crossing"]["home"]["title"], home.heading)
            self.assertNotIn(modules.checks["video"], view.targets.values())
            self.assertFalse(view.perform("history", "", "press", ""))
            self.assertEqual(view.snapshot(), snapshot)
            refresh.assert_not_called()
        self.window.navigate("settings")
        self.assertEqual(set(view.snapshot()["crossing"]), {"modules", "home"})
        self.window.navigate("modules")
        self.assertEqual(view.snapshot()["crossing"], {})

    def test_workspace_registry_excludes_secrets_and_hidden_actions(self):
        view = Workspace(self.window, lambda *_: None)
        self.page.secret.setText("never-send-this-secret")
        account = self.window.navigate("account")
        view.snapshot()
        code = account.code._workspace_key
        self.assertTrue(view.perform("account", code, "input", "test-one-time-code"))
        self.assertNotIn("test-one-time-code", repr(view.snapshot()))
        self.assertNotIn("never-send-this-secret", repr(view.snapshot()))
        account.sign_in.hide()
        self.assertFalse(view.perform("account", code, "input", "new-code"))
        self.window.navigate("history")
        history = view.snapshot()
        self.assertEqual(account.code.text(), "")
        self.assertEqual(history["route"], "history")
        disabled = self.window.pages["history"][0].open
        self.assertFalse(view.perform("history", disabled._workspace_key, "press", ""))

    def test_workspace_saves_shortcuts_via_the_module_controller(self):
        view = Workspace(self.window, lambda *_: None)
        modules = self.window.navigate("modules")
        view.snapshot()
        self.assertTrue(view.perform("modules", modules.checks["video"]._workspace_key, "switch", "0"))
        self.assertTrue(modules.save())
        self.assertNotIn("video", [item["value"] for item in view.snapshot()["rail"]])
        self.assertNotIn("video", self.store.settings()["rail_modules"].split(","))

    def test_goose_and_wallpaper_render_inside_the_web_shell(self):
        p = self.page
        p.using_web = lambda: True
        p.controls_bridge = Mock()
        p.controls_view = QWidget()
        self.window.surfaces.addWidget(p.controls_view)
        self.window.surfaces.setCurrentWidget(p.controls_view)
        view = Workspace(self.window, lambda *_: None)
        for key in ("goose", "wallpaper"):
            with self.subTest(route=key):
                self.window.navigate(key)
                self.assertEqual(self.window.current_key, key)
                # 不再切回原生层：网页层直接投影这两个模块。
                self.assertIs(self.window.surfaces.currentWidget(), p.controls_view)
                state = view.snapshot()
                page = self.window.pages[key][0]
                self.assertEqual(state["page"]["title"], page.heading)
                self.assertTrue(state["page"]["body"]["children"])
        # 旧设置页入口仍能跳回模块，且不会与 navigate() 互相递归。
        p.open_section("goose")
        self.assertEqual(self.window.current_key, "goose")

    def test_goose_fields_and_numbers_round_trip_through_the_bridge(self):
        p = self.page
        p.using_web = lambda: True
        p.controls_bridge = Mock()
        p.controls_view = QWidget()
        self.window.surfaces.addWidget(p.controls_view)
        view = Workspace(self.window, lambda *_: None)
        goose = self.window.navigate("goose")
        state = view.snapshot()
        fields = [node for node in _flatten(state["page"]["body"])
                  if node.get("kind") == "field" and node.get("id")]
        self.assertTrue(fields, "桌鹅页应投影出可编辑字段")
        self.assertTrue(all("value" in node for node in fields))
        folder = fields[0]
        self.assertTrue(view.perform("goose", folder["id"], "input", "D:/Goose"))
        self.assertEqual(goose.goose_folder.text(), "D:/Goose")
        # 停步参数在未安装桌鹅时保持禁用：仍要投影出来，但桥接必须拒绝写入。
        numeric = [node for node in _flatten(view.snapshot()["page"]["body"])
                   if node.get("kind") == "field" and node.get("numeric")]
        self.assertTrue(numeric, "停步参数应投影为数值字段")
        self.assertFalse(view.perform("goose", numeric[0]["id"], "input", "2"))

    def test_workspace_registry_excludes_secrets_and_hidden_actions(self):
        view = Workspace(self.window, lambda *_: None)
        self.page.secret.setText("never-send-this-secret")
        account = self.window.navigate("account")
        view.snapshot()
        code = account.code._workspace_key
        self.assertTrue(view.perform("account", code, "input", "test-one-time-code"))
        self.assertNotIn("test-one-time-code", repr(view.snapshot()))
        self.assertNotIn("never-send-this-secret", repr(view.snapshot()))
        account.sign_in.hide()
        self.assertFalse(view.perform("account", code, "input", "new-code"))
        self.window.navigate("history")
        history = view.snapshot()
        self.assertEqual(account.code.text(), "")
        self.assertEqual(history["route"], "history")
        disabled = self.window.pages["history"][0].open
        self.assertFalse(view.perform("history", disabled._workspace_key, "press", ""))

    def test_workspace_saves_shortcuts_via_the_module_controller(self):
        view = Workspace(self.window, lambda *_: None)
        modules = self.window.navigate("modules")
        view.snapshot()
        self.assertTrue(view.perform("modules", modules.checks["video"]._workspace_key, "switch", "0"))
        self.assertTrue(modules.save())
        self.assertNotIn("video", [item["value"] for item in view.snapshot()["rail"]])
        self.assertNotIn("video", self.store.settings()["rail_modules"].split(","))

    def test_goose_and_wallpaper_render_inside_the_web_shell(self):
        p = self.page
        p.using_web = lambda: True
        p.controls_bridge = Mock()
        p.controls_view = QWidget()
        self.window.surfaces.addWidget(p.controls_view)
        self.window.surfaces.setCurrentWidget(p.controls_view)
        view = Workspace(self.window, lambda *_: None)
        for key in ("goose", "wallpaper"):
            with self.subTest(route=key):
                self.window.navigate(key)
                self.assertEqual(self.window.current_key, key)
                # 不再切回原生层：网页层直接投影这两个模块。
                self.assertIs(self.window.surfaces.currentWidget(), p.controls_view)
                state = view.snapshot()
                page = self.window.pages[key][0]
                self.assertEqual(state["page"]["title"], page.heading)
                self.assertTrue(state["page"]["body"]["children"])
        # 旧设置页入口仍能跳回模块，且不会与 navigate() 互相递归。
        p.open_section("goose")
        self.assertEqual(self.window.current_key, "goose")

    def test_goose_fields_and_numbers_round_trip_through_the_bridge(self):
        p = self.page
        p.using_web = lambda: True
        p.controls_bridge = Mock()
        p.controls_view = QWidget()
        self.window.surfaces.addWidget(p.controls_view)
        view = Workspace(self.window, lambda *_: None)
        goose = self.window.navigate("goose")
        state = view.snapshot()
        fields = [node for node in _flatten(state["page"]["body"])
                  if node.get("kind") == "field" and node.get("id")]
        self.assertTrue(fields, "桌鹅页应投影出可编辑字段")
        self.assertTrue(all("value" in node for node in fields))
        folder = fields[0]
        self.assertTrue(view.perform("goose", folder["id"], "input", "D:/Goose"))
        self.assertEqual(goose.goose_folder.text(), "D:/Goose")
        # 未安装桌鹅时停步参数保持禁用：仍要投影成数值字段，但桥接必须拒绝写入。
        numeric = [node for node in _flatten(view.snapshot()["page"]["body"])
                   if node.get("kind") == "field" and node.get("numeric")]
        self.assertTrue(numeric, "停步参数应投影为数值字段")
        self.assertFalse(view.perform("goose", numeric[0]["id"], "input", "2"))

    def test_missing_examples_falls_back_to_classic_without_webview(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        Store(root).update_settings({"ui_material": "glass"})
        with patch("evetech.app.install_root", return_value=root), \
                patch("evetech.ui.preferences.install_root", return_value=root), \
                patch("evetech.ui.preferences.load_settings_controls",
                      side_effect=AssertionError("缺少 examples 时不应初始化 WebView2")) as loader:
            window = create_window(root)
            self.addCleanup(window.close)
            self.app.processEvents()
            QTest.qWait(20)
            page = window.pages["settings"][0]
            self.assertEqual(window.settings_values.get("ui_material"), "classic")
            self.assertEqual(page.values.get("ui_material"), "classic")
            self.assertEqual(page.material.currentData(), "classic")
            self.assertIsNone(page.controls_view)
            self.assertEqual(loader.call_count, 0)
            page.open_section("appearance")
            self.assertTrue(page.buttons["appearance"].isChecked())

    def test_classic_theme_previews_follow_the_selected_palette(self):
        p = self.page
        p.material.setCurrentIndex(p.material.findData("classic"))
        self.assertTrue(p.save_appearance())
        self.app.processEvents()
        self.assertIsNone(p.controls_view)
        self.assertEqual(len(p.theme_choices.buttons()), p.theme.count())
        for key in ("pine", "sand", "graphite", "dark", "light"):
            index = p.theme.findData(key)
            choice = p.theme_choices.button(index)
            self.assertTrue(choice.isVisible())
            self.assertEqual(choice.accessibleName(), p.theme.itemText(index))
            choice.click()
            self.assertEqual(p.theme.currentData(), key)
            self.assertEqual(p.theme_choices.checkedId(), index)
        self.assertEqual(self.store.settings()["theme"], "light")
        p.theme.setCurrentIndex(p.theme.findData("pine"))
        self.assertEqual(p.theme_choices.checkedId(), p.theme.currentIndex())
        p.appearance_apply.click()
        self.assertEqual(self.store.settings()["theme"], "pine")
        self.assertFalse(glass_enabled())
        self.assertEqual(p.section_widgets["appearance"].horizontalScrollBar().maximum(), 0)

    def test_classic_same_palette_and_back(self):
        p = self.page
        for material in ("classic", "glass"):
            p.material.setCurrentIndex(p.material.findData(material))
            self.assertTrue(p.save_appearance())
            self.assertEqual(glass_enabled(), material == "glass")
            self.assertEqual(self.store.settings()["ui_material"], material)

    def test_glass_surface_waits_for_first_paint(self):
        p = self.page
        view = QWidget()
        self.window.surfaces.addWidget(view)
        p.controls_view = view
        p.controls_ready = True
        p.controls_painted = False
        p.select_surface()
        self.assertEqual(self.window.surfaces.currentIndex(), 0)
        SettingsBridge(view, p).painted("light")
        self.assertTrue(p.controls_painted)
        self.assertIs(self.window.surfaces.currentWidget(), view)

    def test_glass_publishes_state_before_first_paint_without_switching(self):
        p = self.page

        class View(QWidget):
            def page(self):
                return self

            def setBackgroundColor(self, _color):
                pass

        p.controls_view = View()
        p.controls_bridge = Mock()
        p.controls_ready = True
        p.controls_painted = False
        p.sync_controls()
        p.controls_bridge.publish.assert_called_once()
        self.assertEqual(self.window.surfaces.currentIndex(), 0)

    def test_controls_wait_for_window_to_be_shown(self):
        p = self.page
        self.window.hide()
        QTest.qWait(1)
        with patch("evetech.ui.preferences.load_settings_controls",
                   return_value=(None, None)) as loader:
            p.start_controls()
            loader.assert_not_called()
            self.assertTrue(p._window_show_filter)
            self.window.show()
            QTest.qWait(50)
            loader.assert_called()

    def test_switching_to_classic_releases_glass_view(self):
        p = self.page
        view = QWidget()
        view.stop = Mock()
        self.window.surfaces.addWidget(view)
        self.window.surfaces.setCurrentWidget(view)
        p.controls_view = view
        p.controls_bridge = Mock()
        p.controls_ready = True
        p.controls_painted = True
        p.values["ui_material"] = "classic"
        p.start_controls()
        view.stop.assert_called_once()
        self.assertIsNone(p.controls_view)
        self.assertIsNone(p.controls_bridge)
        self.assertFalse(p.controls_ready)
        self.assertFalse(p.controls_painted)
        self.assertEqual(self.window.surfaces.currentIndex(), 0)

    def test_bridge_validates_commands_and_does_not_persist_api_secret(self):
        bridge = SettingsBridge(self.page, self.page)
        bridge.watch()
        self.assertFalse(bridge.action("unknown"))
        self.assertFalse(bridge.applyAppearance("not-a-theme", "glass", 0, 0))
        self.assertFalse(bridge.saveMonitor(98, True, True, "", False))
        self.assertTrue(bridge.saveMonitor(45, False, True, "", self.page.startup.isChecked()))
        self.assertEqual(self.store.settings()["low_volume_threshold"], "45")
        self.assertTrue(bridge.saveAI("api", "https://example.org/v1/chat/completions",
                                     "test-model", "temporary-secret", "", ""))
        self.assertNotIn("temporary-secret", repr(self.store.settings()))
        self.assertTrue(bridge.saveAI("api", "https://example.org/v1/chat/completions",
                                     "next-model", "", "", ""))
        self.assertEqual(self.page.config().token, "temporary-secret")
        self.assertTrue(bridge.saveMemory(False))
        self.assertEqual(self.store.settings()["memory_alerts"], "0")
        self.assertFalse(self.page.memory_alerts.isChecked())
        goose = self.window.pages["goose"][0]
        goose.goose_controls.setEnabled(False)
        self.assertTrue(bridge.saveKeyboard(False))
        self.assertEqual(self.store.settings()["touch_keyboard_enabled"], "0")
        self.assertEqual(self.store.settings()["ai_model"], "next-model")
        self.assertTrue(bridge.saveUpdates(False))
        self.assertEqual(self.store.settings()["update_check"], "0")
        self.assertEqual(self.page.config().model, "next-model")
