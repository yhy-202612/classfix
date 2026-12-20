"""PPT 跟踪分页：当前放映课件、默认启用、聚合操作与灰色不可用。"""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QPushButton

from evetech.app import create_window
from evetech.storage import Store


class PptTrackTest(unittest.TestCase):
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
        deck = base / "第 3 课 光的折射.pptx"
        deck.write_bytes(b"deck fixture")
        window = create_window(base)
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        return base, deck, window

    def page(self, window):
        window.navigate("ppt_track")
        self.app.processEvents()
        return window.pages["ppt_track"][0]

    def test_context_menu_requires_confirmation_and_can_be_removed(self):
        from PySide6.QtWidgets import QMessageBox
        _, _, window = self.make_window()
        page = self.page(window)
        with patch("evetech.ui.ppt_track.ppt_menu.installed", side_effect=[False, False, True]), \
                patch("evetech.ui.ppt_track.ppt_menu.configure") as configure, \
                patch.object(QMessageBox, "question", side_effect=[QMessageBox.StandardButton.No,
                             QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Yes]), \
                patch.object(QMessageBox, "information"):
            page.menu_button.click()
            configure.assert_not_called()
            page.menu_button.click()
            configure.assert_called_once_with(True)
            page.menu_button.click()
            configure.assert_called_with(False)

    def test_module_is_enabled_by_default(self):
        base, _deck, window = self.make_window()
        self.assertIn("ppt_track", window.pages)
        self.assertTrue(window.rail_buttons["ppt_track"].isVisibleTo(window))
        self.assertIn("ppt_track", window.rail_quick_modules())
        page = self.page(window)
        self.assertTrue(page.track_switch.isChecked())
        self.assertTrue(page.enabled)

    def test_empty_state_lists_operations_with_reasons(self):
        _base, _deck, window = self.make_window()
        page = self.page(window)
        self.assertIn("当前没有正在放映的课件", page.deck.text())
        buttons = {item.text(): item for item in page.ops_body.findChildren(QPushButton)}
        self.assertIn("打开视频清单", buttons)
        self.assertIn("开始诊断", buttons)
        self.assertIn("开始检查", buttons)
        self.assertIn("打开记录", buttons)
        self.assertFalse(buttons["打开视频清单"].isEnabled())
        self.assertFalse(buttons["开始诊断"].isEnabled())
        self.assertFalse(buttons["开始检查"].isEnabled())
        self.assertTrue(buttons["打开记录"].isEnabled())

    def test_watcher_announces_playing_deck_and_enables_module_actions(self):
        _base, deck, window = self.make_window()
        page = self.page(window)
        window.watcher.presentation_changed.emit(str(deck), 7)
        window.watcher.slideshow_active = True
        window.watcher.slideshow_changed.emit(True)
        window.watcher.status.emit("正在监视 PowerPoint")
        self.app.processEvents()
        self.assertEqual(page.deck.text(), deck.name)
        self.assertEqual(page.deck_path.text(), str(deck))
        self.assertIn("正在放映", page.deck_state.text())
        self.assertIn("第 7 页", page.deck_state.text())
        buttons = {item.text(): item for item in page.ops_body.findChildren(QPushButton)}
        self.assertTrue(buttons["打开视频清单"].isEnabled())
        self.assertTrue(buttons["开始诊断"].isEnabled())
        self.assertTrue(buttons["开始检查"].isEnabled())

    def test_audio_action_requires_active_slideshow(self):
        _base, deck, window = self.make_window()
        page = self.page(window)
        window.watcher.presentation_changed.emit(str(deck), 2)
        window.watcher.slideshow_active = False
        window.watcher.slideshow_changed.emit(False)
        buttons = {item.text(): item for item in page.ops_body.findChildren(QPushButton)}
        self.assertFalse(buttons["开始检查"].isEnabled())
        window.watcher.slideshow_active = True
        window.watcher.slideshow_changed.emit(True)
        buttons = {item.text(): item for item in page.ops_body.findChildren(QPushButton)}
        self.assertTrue(buttons["开始检查"].isEnabled())

    def test_video_list_action_brings_the_deck_into_video_page(self):
        _base, deck, window = self.make_window()
        page = self.page(window)
        window.watcher.presentation_changed.emit(str(deck), 1)
        buttons = {item.text(): item for item in page.ops_body.findChildren(QPushButton)}
        with patch("evetech.ui.video.VideoLibraryDialog") as dialog:
            buttons["打开视频清单"].click()
        self.assertEqual(window.current_key, "video")
        self.assertEqual(window.pages["video"][0].deck_path, str(deck))
        dialog.assert_called_once()

    def test_turning_tracking_off_hides_deck_and_persists(self):
        base, deck, window = self.make_window()
        page = self.page(window)
        window.watcher.presentation_changed.emit(str(deck), 1)
        page.track_switch.setChecked(False)
        self.assertFalse(page.enabled)
        self.assertIn("PPT 跟踪已关闭", page.deck.text())
        self.assertEqual(Store(base).settings()["ppt_track_enabled"], "0")
        window.close()
        reopened = create_window(base)
        self.addCleanup(reopened.close)
        reopened_page = self.page(reopened)
        self.assertFalse(reopened_page.track_switch.isChecked())
        self.assertIn("PPT 跟踪已关闭", reopened_page.deck.text())

    def test_repair_failure_before_any_deck_survives_restart(self):
        from evetech.powerpoint_errors import _classify
        base, _, window = self.make_window()
        page = self.page(window)
        watcher = window.watcher
        watcher.processes_changed.emit((4567,))
        self.assertIn("4567", page.process.text())
        message = "PowerPoint 未能修复此演示文稿。"
        error = _classify(1, 4567, "PowerPoint", [message])
        self.assertTrue(error.open_failure)
        watcher._report_dialog_errors([error])
        watcher._report_dialog_errors([])
        watcher.processes_changed.emit(())
        self.assertIn(message, page.last_error.text())
        self.assertIn("4567", page.last_error.text())
        self.assertTrue(page.inspect.isEnabled())
        window.close()
        reopened = create_window(base)
        self.addCleanup(reopened.close)
        reopened.show()
        other = self.page(reopened)
        self.assertIn(message, other.last_error.text())
        self.assertEqual(Store(base).records(1, "office_dialog")[0].latest.facts["pid"], 4567)
        with patch("evetech.ui.ppt_track.QDialog.exec") as show, patch(
                "evetech.ui.ppt_track.QPlainTextEdit.setPlainText") as render:
            other.display_log("模拟 Application 事件 300")
            show.assert_called_once()
            self.assertIn(message, render.call_args.args[0])
            self.assertIn("事件 300", render.call_args.args[0])

    def test_editing_deck_without_show(self):
        from types import SimpleNamespace
        _, deck, window = self.make_window()
        page = self.page(window)
        window.watcher._inspect_slide_shows(SimpleNamespace(
            SlideShowWindows=SimpleNamespace(Count=0),
            ActivePresentation=SimpleNamespace(FullName=str(deck))))
        self.assertEqual(page.path, str(deck))
        self.assertFalse(page.slideshow_active)
        self.assertEqual(page.slide, 0)

    def test_status_text_is_visible_before_any_deck(self):
        _base, _deck, window = self.make_window()
        page = self.page(window)
        window.watcher.status.emit("等待 PowerPoint")
        self.assertEqual(page.deck_state.text(), "等待 PowerPoint")


if __name__ == "__main__":
    unittest.main()
