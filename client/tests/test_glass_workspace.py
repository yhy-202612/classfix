"""Navigation, shared settings and small-window regressions (Qt offscreen)."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from evetech.app import create_window
from evetech.storage import Store
from evetech.ui.glass import glass_enabled
from evetech.ui.theme_transition import SweepBridge, ThemeTransition
from evetech.ui.web_controls import SettingsBridge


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

    def test_native_deck_keeps_edits_and_does_not_scroll_the_shell(self):
        p = self.page
        self.assertEqual(list(p.buttons), ["appearance", "monitor", "goose", "ai", "wallpaper", "updates"])
        p.open_section("ai")
        p.model.setText("draft-model")
        for section in ("updates", "monitor", "appearance", "ai"):
            p.open_section(section)
        self.assertFalse(p.sections.previous.isHidden())
        QTest.qWait(450)
        self.assertIs(p.sections.currentWidget(), p.section_widgets["ai"])
        self.assertEqual(p.model.text(), "draft-model")
        self.assertTrue(p.buttons["ai"].isChecked())
        self.assertTrue(p.sections.previous.isHidden())
        self.assertEqual(self.window.pages["settings"][1].verticalScrollBar().value(), 0)

    def test_swapping_routes_during_slide_and_resize_resets_the_offset(self):
        for route in ("video", "modules", "history", "audio", "settings"):
            self.window.navigate(route)
            QTest.qWait(20)
        self.window.resize(1040, 690)
        self.app.processEvents()
        self.assertEqual(self.window.stack.currentWidget().pos(), QPoint(0, 0))
        self.assertTrue(self.window.stack.previous.isHidden())
        self.assertTrue(self.window.stack.previous.pixmap().isNull())

    def test_sweep_retains_old_pixels_until_compositor_finishes(self):
        view = QWidget(self.window)
        view.page = Mock()
        bridge = SweepBridge(view)
        sweep = ThemeTransition(self.window, Path("sweep.html"))
        with patch("evetech.ui.theme_transition.load_local_view", return_value=(view, bridge)), \
                patch.object(self.page, "controls_view", self.page), patch.object(sweep, "encode"):
            self.assertTrue(sweep.start(self.window.mapToGlobal(QPoint(50, 50)), lambda: None))
            view.page().setBackgroundColor.assert_called_once_with(Qt.GlobalColor.transparent)
            bridge.ready()
            bridge.loaded()
            bridge.loaded()
            view.page().runJavaScript.assert_called_once_with("window.playScene()")
            self.assertTrue(sweep.cover.isVisible())
            self.assertFalse(sweep.cover.pixmap().isNull())
            bridge.done()
            self.assertFalse(sweep.active)
            self.assertTrue(sweep.cover.isHidden())
            self.assertTrue(view.isHidden())

    def test_classic_same_palette_and_back(self):
        p = self.page
        for material in ("classic", "glass"):
            p.material.setCurrentIndex(p.material.findData(material))
            self.assertTrue(p.save_appearance())
            self.assertEqual(glass_enabled(), material == "glass")
            self.assertEqual(self.store.settings()["ui_material"], material)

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
        self.assertEqual(self.store.settings()["ai_model"], "test-model")
        self.assertTrue(bridge.saveUpdates(False))
        self.assertEqual(self.store.settings()["update_check"], "0")
        self.assertEqual(self.page.config().model, "test-model")
