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

    def test_defaults_are_the_four_existing_modules(self):
        _base, window = self.make_window()
        self.assertEqual(list(DEFAULT_RAIL_MODULES), ["aid", "video", "audio", "check"])
        self.assertEqual(window.rail_quick_modules(), list(DEFAULT_RAIL_MODULES))
        for key, _title, _description in MODULES:
            self.assertTrue(window.rail_buttons[key].isVisibleTo(window), key)
        page = self.modules_page(window)
        self.assertEqual([key for key in page.checks], list(DEFAULT_RAIL_MODULES))
        self.assertTrue(all(box.isChecked() for box in page.checks.values()))

    def test_module_list_lists_every_module_and_opens_it(self):
        _base, window = self.make_window()
        page = self.modules_page(window)
        opened = [item for item in page.findChildren(QPushButton) if item.text() == "打开"]
        self.assertEqual(len(opened), len(MODULES))
        titles = {item.text() for item in page.findChildren(type(page.status))}
        for _key, title, _description in MODULES:
            self.assertIn(title, titles)
        opened[-1].click()
        self.assertEqual(window.current_key, MODULES[-1][0])

    def test_custom_selection_hides_rail_entries_and_persists(self):
        base, window = self.make_window()
        page = self.modules_page(window)
        for key in ("video", "audio", "check"):
            page.checks[key].setChecked(False)
        self.assertTrue(page.save())
        self.assertEqual(window.rail_quick_modules(), ["aid"])
        self.assertTrue(window.rail_buttons["aid"].isVisibleTo(window))
        for key in ("video", "audio", "check"):
            self.assertFalse(window.rail_buttons[key].isVisibleTo(window), key)
        self.assertEqual(Store(base).settings()["rail_modules"], "aid")
        self.assertIn("故障急救", page.status.text())
        window.close()
        reopened = create_window(base)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.rail_quick_modules(), ["aid"])
        self.assertFalse(reopened.rail_buttons["video"].isVisibleTo(reopened))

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
        self.assertEqual(window.rail_quick_modules(), ["video", "audio", "check"])
        page.reset()
        self.assertEqual(window.rail_quick_modules(), list(DEFAULT_RAIL_MODULES))
        self.assertEqual(Store(base).settings()["rail_modules"], "aid,video,audio,check")

    def test_saved_value_parsing_ignores_unknown_keys(self):
        self.assertEqual(parse_rail_modules(""), list(DEFAULT_RAIL_MODULES))
        self.assertEqual(parse_rail_modules("bogus"), list(DEFAULT_RAIL_MODULES))
        self.assertEqual(parse_rail_modules("check, aid"), ["aid", "check"])
        self.assertEqual(parse_rail_modules("video,audio"), ["video", "audio"])
