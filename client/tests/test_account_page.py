"""账号与积分分页：登录、积分用途卡（缩放 / 跳转 / 直接分析 / 灰色不可用）。"""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from evetech import cloud
from evetech.app import create_window
from evetech.points_usage import POINT_USAGE
from evetech.storage import Store


class AccountPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch("evetech.app.cloud.load_cache", return_value={
            "fetched": time.time(), "payload": {},
        }))

    def make_window(self, signed_in=False):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        if signed_in:
            Store(base).update_settings({"cloud_token": "t", "cloud_phone": "13800001234"})
        window = create_window(base)
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        if signed_in:
            window.pages["account"][0].account.points = 11
            window.pages["account"][0].paint()
        return base, window

    def page(self, window):
        window.navigate("account")
        self.app.processEvents()
        return window.pages["account"][0]

    def test_account_is_own_page_and_not_in_default_rail(self):
        _base, window = self.make_window()
        self.assertIn("account", window.pages)
        self.assertFalse(window.rail_buttons["account"].isVisibleTo(window))
        navigation = [title for _key, title in
                      ((key, window.nav_buttons[key].text()) for key in window.nav_buttons)]
        self.assertIn("账号与积分", navigation)
        self.assertFalse(hasattr(window.pages["settings"][0], "account_message"))

    def test_account_card_opens_the_page(self):
        _base, window = self.make_window()
        window.navigate("home")
        bar = window.account_bar
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
        self.app.processEvents()
        self.assertEqual(window.current_key, "account")

    def test_usage_card_lists_every_point_item_with_costs(self):
        _base, window = self.make_window()
        page = self.page(window)
        self.assertEqual([item["kind"] for item in POINT_USAGE], ["check", "audio", "video"])
        self.assertEqual(set(page.rows), {"check", "audio", "video"})
        self.assertIn("1 积分/次", page.cost_labels["check"].text())
        self.assertIn("2 积分/次", page.cost_labels["video"].text())
        jump = [item for item in page.findChildren(QPushButton) if item.text().startswith("前往")]
        self.assertEqual(len(jump), 3)

    def test_signed_out_grays_direct_analysis_but_keeps_jump(self):
        _base, window = self.make_window()
        page = self.page(window)
        for kind, (run, note) in page.rows.items():
            self.assertFalse(run.isEnabled(), kind)
            self.assertEqual(note.text(), "登录后可用")
        jump = next(item for item in page.findChildren(QPushButton) if item.text() == "前往课前巡检")
        jump.click()
        self.assertEqual(window.current_key, "check")

    def test_signed_in_unavailable_item_shows_reason_and_stays_gray(self):
        _base, window = self.make_window(signed_in=True)
        page = self.page(window)
        page.availability = lambda kind: (False, "需先在「PPT 视频诊断」指定 PPT 课件") if kind == "video" else (True, "")
        page.paint()
        run, note = page.rows["video"]
        self.assertFalse(run.isEnabled())
        self.assertIn("指定 PPT 课件", note.text())
        self.assertTrue(page.rows["check"][0].isEnabled())

    def test_direct_analysis_uses_callback(self):
        _base, window = self.make_window(signed_in=True)
        page = self.page(window)
        called = []
        page.availability = lambda kind: (True, "")
        page.run_analysis = lambda kind: called.append(kind) or True
        page.paint()
        page.rows["check"][0].click()
        self.assertEqual(called, ["check"])

    def test_unavailable_direct_analysis_does_not_run(self):
        _base, window = self.make_window(signed_in=True)
        page = self.page(window)
        called = []
        page.availability = lambda kind: (False, "先运行一次课前巡检，再回来分析")
        page.run_analysis = lambda kind: called.append(kind) or True
        page.paint()
        run, note = page.rows["check"]
        self.assertFalse(run.isEnabled())
        self.assertIn("先运行一次课前巡检", note.text())
        run.click()  # 灰色按钮点不动，也不会启动分析
        page.run_direct("check")
        self.assertEqual(called, [])
        self.assertIn("先运行一次课前巡检", page.message.text())

    def test_usage_card_collapses_and_remembers_state(self):
        base, window = self.make_window()
        page = self.page(window)
        self.assertFalse(page.usage_body.isHidden())
        page.toggle_usage()
        self.assertTrue(page.usage_body.isHidden())
        self.assertEqual(page.usage_toggle.text(), "展开")
        self.assertEqual(Store(base).settings()["points_usage_collapsed"], "1")
        window.close()
        reopened = create_window(base)
        self.addCleanup(reopened.close)
        reopened_page = self.page(reopened)
        self.assertTrue(reopened_page.usage_body.isHidden())
        reopened_page.toggle_usage()
        self.assertFalse(reopened_page.usage_body.isHidden())

    def test_signed_in_summary_and_sign_out(self):
        _base, window = self.make_window(signed_in=True)
        page = self.page(window)
        self.assertIn("138****1234", page.summary.text())
        self.assertIn("11 积分", page.summary.text())
        self.assertFalse(page.sign_in.isVisibleTo(page))
        page.sign_out()
        self.assertEqual(page.account.token, "")
        self.assertTrue(page.sign_in.isVisibleTo(page))
        self.assertFalse(page.rows["check"][0].isEnabled())


if __name__ == "__main__":
    unittest.main()
