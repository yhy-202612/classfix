import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QPushButton

from evetech.app import create_window
from evetech.storage import Store
from evetech.ui.window import DEFAULT_RAIL_MODULES, MODULES, parse_rail_modules


class ModulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch("evetech.app.cloud.load_cache", return_value={
            "fetched": time.time(), "payload": {},
        }))

    def make_window(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        window = create_window(base)
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        return base, window

    def modules_page(self, window):
        window.navigate("modules")
        self.app.processEvents()
        return window.pages["modules"][0]

    def test_defaults_are_four_diagnostics_plus_ppt_tracking(self):
        _base, window = self.make_window()
        self.assertEqual(list(DEFAULT_RAIL_MODULES), ["aid", "video", "audio", "check", "ppt_track"])
        self.assertEqual(window.rail_quick_modules(), list(DEFAULT_RAIL_MODULES))
        for key in DEFAULT_RAIL_MODULES:
            self.assertTrue(window.rail_buttons[key].isVisibleTo(window), key)
        # 桌鹅、壁纸和账号分页是模块，但默认不进左侧快捷入口。
        for key in ("goose", "wallpaper", "account"):
            self.assertFalse(window.rail_buttons[key].isVisibleTo(window), key)
        page = self.modules_page(window)
        self.assertEqual([key for key in page.checks], [key for key, _t, _d in MODULES])
        for key in DEFAULT_RAIL_MODULES:
            self.assertTrue(page.checks[key].isChecked(), key)
        for key in ("goose", "wallpaper", "account"):
            self.assertFalse(page.checks[key].isChecked(), key)

    def test_module_list_lists_every_module_and_opens_it(self):
        _base, window = self.make_window()
        page = self.modules_page(window)
        opened = [item for item in page.findChildren(QPushButton) if item.text() == "打开"]
        self.assertEqual(len(opened), len(MODULES))
        self.assertEqual(len(MODULES), 8)
        titles = {item.text() for item in page.findChildren(type(page.status))}
        for _key, title, _description in MODULES:
            self.assertIn(title, titles)
        opened[-1].click()
        self.assertEqual(window.current_key, MODULES[-1][0])
        self.assertEqual(MODULES[-1][0], "account")

    def test_goose_and_wallpaper_modules_open(self):
        _base, window = self.make_window()
        window.navigate("goose")
        self.assertEqual(window.current_key, "goose")
        self.assertTrue(hasattr(window.pages["goose"][0], "goose_enabled"))
        window.navigate("wallpaper")
        self.assertEqual(window.current_key, "wallpaper")
        self.assertTrue(hasattr(window.pages["wallpaper"][0], "aurora_apply"))

    def test_custom_selection_hides_rail_entries_and_persists(self):
        base, window = self.make_window()
        page = self.modules_page(window)
        for key in ("video", "audio", "check"):
            page.checks[key].setChecked(False)
        self.assertTrue(page.save())
        self.assertEqual(window.rail_quick_modules(), ["aid", "ppt_track"])
        self.assertTrue(window.rail_buttons["aid"].isVisibleTo(window))
        for key in ("video", "audio", "check"):
            self.assertFalse(window.rail_buttons[key].isVisibleTo(window), key)
        self.assertEqual(Store(base).settings()["rail_modules"], "aid,ppt_track")
        self.assertIn("故障急救", page.status.text())
        window.close()
        reopened = create_window(base)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.rail_quick_modules(), ["aid", "ppt_track"])
        self.assertFalse(reopened.rail_buttons["video"].isVisibleTo(reopened))

    def test_can_add_goose_and_wallpaper_to_the_rail(self):
        base, window = self.make_window()
        page = self.modules_page(window)
        page.checks["goose"].setChecked(True)
        page.checks["wallpaper"].setChecked(True)
        self.assertTrue(page.save())
        self.assertEqual(window.rail_quick_modules(),
                         ["aid", "video", "audio", "check", "ppt_track", "goose", "wallpaper"])
        self.assertTrue(window.rail_buttons["goose"].isVisibleTo(window))
        self.assertTrue(window.rail_buttons["wallpaper"].isVisibleTo(window))
        self.assertEqual(Store(base).settings()["rail_modules"], "aid,video,audio,check,ppt_track,goose,wallpaper")

    def test_save_and_reset_buttons_apply_clicked_changes(self):
        base, window = self.make_window()
        page = self.modules_page(window)
        page.checks["video"].setChecked(False)
        button = next(item for item in page.findChildren(QPushButton) if item.text() == "保存快捷入口")
        button.click()
        expected = [key for key in DEFAULT_RAIL_MODULES if key != "video"]
        self.assertEqual(window.rail_quick_modules(), expected)
        self.assertEqual(Store(base).settings()["rail_modules"], ",".join(expected))
        reset = next(item for item in page.findChildren(QPushButton) if item.text() == "恢复默认")
        reset.click()
        self.assertEqual(window.rail_quick_modules(), list(DEFAULT_RAIL_MODULES))

    def test_hidden_module_stays_reachable(self):
        _base, window = self.make_window()
        page = self.modules_page(window)
        page.checks["video"].setChecked(False)
        page.save()
        self.assertFalse(window.rail_buttons["video"].isVisibleTo(window))
        window.navigate("video")
        self.assertEqual(window.current_key, "video")

    def test_cannot_save_an_empty_selection(self):
        base, window = self.make_window()
        page = self.modules_page(window)
        for box in page.checks.values():
            box.setChecked(False)
        self.assertFalse(page.save())
        self.assertIn("至少保留一个", page.status.text())
        self.assertEqual(window.rail_quick_modules(), list(DEFAULT_RAIL_MODULES))
        self.assertNotIn("rail_modules", Store(base).settings() or {})

    def test_reset_restores_defaults(self):
        base, window = self.make_window()
        page = self.modules_page(window)
        page.checks["aid"].setChecked(False)
        page.save()
        self.assertEqual(window.rail_quick_modules(), ["video", "audio", "check", "ppt_track"])
        page.reset()
        self.assertEqual(window.rail_quick_modules(), list(DEFAULT_RAIL_MODULES))
        self.assertEqual(Store(base).settings()["rail_modules"], "aid,video,audio,check,ppt_track")

    def test_settings_page_no_longer_holds_goose_or_wallpaper(self):
        _base, window = self.make_window()
        preferences = window.pages["settings"][0]
        self.assertFalse(hasattr(preferences, "goose_enabled"))
        self.assertFalse(hasattr(preferences, "wallpaper_status"))
        self.assertNotIn("goose", preferences.section_widgets)
        self.assertNotIn("wallpaper", preferences.section_widgets)
        # 旧版设置页（以及上游液态玻璃设置页）里的入口改成打开模块。
        preferences.open_section("goose")
        self.assertEqual(window.current_key, "goose")
        window.navigate("settings")
        preferences.open_section("wallpaper")
        self.assertEqual(window.current_key, "wallpaper")

    def test_saved_value_parsing_ignores_unknown_keys(self):
        self.assertEqual(parse_rail_modules(""), list(DEFAULT_RAIL_MODULES))
        self.assertEqual(parse_rail_modules("bogus"), list(DEFAULT_RAIL_MODULES))
        self.assertEqual(parse_rail_modules("check, aid"), ["aid", "check"])
        self.assertEqual(parse_rail_modules("goose, wallpaper, video"), ["video", "goose", "wallpaper"])
