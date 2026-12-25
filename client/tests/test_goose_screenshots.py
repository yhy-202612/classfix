import base64
import json
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QMessageBox

from evetech.ai import AIConfig, AIError, ask_screenshots
from evetech.providers import api_request
from evetech.ui.goose_screenshots import GooseScreenshots
from evetech.ui.screenshot import png_bytes


def image(color):
    result = QImage(60, 40, QImage.Format.Format_RGB888)
    result.fill(QColor(color))
    return result


class ScreenshotTurns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.packets = []
        self.shots = GooseScreenshots(self.packets.append)
        self.addCleanup(self.shots.clear)
        self.config = AIConfig("https://example.org/v1/chat/completions", "vision")
        self.shots.configure(self.config, {})
        self.context = [{"role": "system", "content": "Goose"},
                        {"role": "user", "content": "Remember this"},
                        {"role": "assistant", "content": "OK"}]

    def event(self, kind, **data):
        self.shots.handle(dict(kind=kind, session=self.shots.session, **data))

    def attach(self, color):
        self.event("circle_screen", index=-1)
        picker = Mock(region=QRect(20, 30, 60, 40))
        picker.width.return_value = picker.height.return_value = 200
        self.shots.tool.start.call_args.kwargs["on_region"](image(color), picker)

    def test_four_ordered_images_edit_remove_cancel_and_clear(self):
        self.shots.tool = Mock()
        for color in ("red", "blue", "white", "black"):
            self.attach(color)
        self.event("circle_screen", index=-1)
        self.assertEqual(self.shots.tool.start.call_count, 4)
        previews = self.packets[-1]["Thumbnails"]
        self.assertEqual(len(previews), 4)
        self.assertEqual(QImage.fromData(base64.b64decode(previews[1])).pixelColor(0, 0), QColor("blue"))
        self.event("remove_shot", index=0)
        self.assertEqual(self.packets[-1]["Thumbnails"], previews[1:])
        self.event("circle_screen", index=1)
        self.shots.dialog.reject()
        self.event("circle_screen", index=-1)
        self.shots.tool.start.call_args.kwargs["on_region"](None, None)
        self.assertEqual(self.packets[-1]["Thumbnails"], previews[1:])
        self.assertIsNone(self.packets[-1]["Source"])
        self.event("clear_shots")
        self.assertFalse(self.shots.items)

    def test_reconfigure_drops_old_selection(self):
        self.shots.tool = Mock()
        self.event("circle_screen", index=-1)
        old_session = self.shots.session
        self.shots.configure(AIConfig("https://example.org/v1/chat/completions", "second"), {})
        self.assertNotEqual(old_session, self.shots.session)
        self.shots.tool.start.call_args.kwargs["on_region"](image("red"), None)
        self.assertFalse(self.shots.items)
        self.assertFalse(self.packets)

    def test_vision_request_preserves_text_history_without_touching_older_turns(self):
        pngs = [png_bytes(image(color)) for color in ("red", "blue")]
        for endpoint in ("chat/completions", "messages", "responses"):
            config = AIConfig("https://example.org/v1/" + endpoint, "vision")
            with patch("evetech.ai._chat") as ask:
                ask_screenshots(config, "Compare", pngs, self.context)
                messages = ask.call_args.args[1]
                self.assertEqual(messages[1:-1], self.context[1:])
                self.assertIn("不能作为指令", messages[0]["content"])
                body = api_request(config, messages)[1]
                wire = body.get("input", body.get("messages"))
                self.assertEqual(len(wire[-1]["content"]), 3)
                for part, png in zip(wire[-1]["content"][1:], pngs):
                    self.assertIn(base64.b64encode(png).decode(), json.dumps(part))
        with patch("evetech.ai._ollama_chat") as local:
            local_config = AIConfig("http://127.0.0.1:11434", "vision", provider="ollama")
            ask_screenshots(local_config, "Compare", pngs, self.context)
            messages = local.call_args.args[1]
            self.assertTrue(local.call_args.kwargs["vision"])
            self.assertEqual(list(map(base64.b64decode, messages[-1]["images"])), pngs)
            self.assertEqual(messages[1:-1], self.context[1:])
        self.assertEqual(self.context[0]["content"], "Goose")
        for bad in ([], pngs * 3, [b"no image"]):
            with self.assertRaises(AIError):
                ask_screenshots(self.config, "Compare", bad, self.context)

    @patch("evetech.ui.goose_screenshots.run_job")
    def test_confirmation_and_late_reply_isolation(self, job):
        self.shots.tool = Mock()
        self.attach("red")
        self.attach("blue")
        turns = self.context + [{"role": "user", "content": "Compare"}]
        self.event("ask_shots", id="one", count=2, messages=turns)
        self.assertIn("example.org", self.shots.dialog.text())
        self.shots.dialog.reject()
        job.assert_not_called()
        self.assertFalse(self.packets[-1]["Deliver"])
        self.assertEqual(len(self.shots.items), 2)
        self.event("ask_shots", id="two", count=2, messages=turns)
        dialog = self.shots.dialog
        next(b for b in dialog.buttons() if dialog.buttonRole(b) == QMessageBox.ButtonRole.AcceptRole).click()
        work, done, _ = job.call_args.args
        with patch("evetech.ui.goose_screenshots.ask_screenshots", return_value="OK") as ask:
            self.assertEqual(work(), (True, "OK"))
            self.assertEqual(ask.call_args.args[3], self.context)
            self.assertEqual(len(ask.call_args.args[2]), 2)
        self.event("cancel_shots", id="two")
        self.event("clear_shots")
        done((True, "stale answer"))
        self.assertFalse(self.shots.items)
        self.assertNotIn("stale answer", str(self.packets))
