"""Download progress in software updates, the phone transfer page and static sites."""

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QWidget


class DownloadProgressUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from evetech.app import create_window

        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.win = create_window(Path(self.tmp), offline=True)
        self.addCleanup(self.win.close)
        self.page = self.win.pages["settings"][0]

    def test_update_progress_bar_lifecycle_and_glass_state(self):
        from evetech.ui.web_controls import SettingsBridge

        manifest = {
            "version": "99.0.0", "size": 1000, "url": "https://example.invalid/update.zip",
            "sha256": "0" * 64, "notes": "",
        }
        plan = {
            "mode": "full", "reason": "", "full_size": 1000,
            "entry": {"url": manifest["url"], "sha256": manifest["sha256"], "size": 1000},
        }
        cache = Path(self.tmp) / "update-cache"
        cache.mkdir()
        self.assertTrue(self.page.update_progress.isHidden())
        with patch("evetech.ui.preferences.update_cache_directory", return_value=cache), \
             patch("evetech.ui.preferences.run_job") as job:
            self.page.start_download(manifest, plan=plan)
            job.assert_called_once()
            self.assertFalse(self.page.update_progress.isHidden())
            self.assertEqual(self.page.update_progress.maximum(), 1000)
            self.assertEqual(self.page.update_progress.value(), 0)
            self.page.progress.update(done=250, total=1000)
            self.page.paint_progress()
            self.assertEqual(self.page.update_progress.value(), 250)
            self.assertIn("25%", self.page.update_status.text())

            class Layer(QWidget):
                def __init__(self):
                    super().__init__()
                    self.states = []

                def push_state(self, state):
                    self.states.append(state)

            layer = Layer()
            bridge = SettingsBridge(layer, self.page)
            bridge.watch()
            with patch.object(self.page, "using_web", return_value=True):
                bridge._publish_now()
                state = layer.states[-1]
                self.assertTrue(state["updateDownloading"])
                self.assertEqual(state["updateProgress"], 250)
                self.assertEqual(state["updateProgressMax"], 1000)
                self.page.download_ready(manifest, plan, {"error": "模拟下载失败"})
                self.assertTrue(self.page.update_progress.isHidden())
                bridge._publish_now()
                self.assertFalse(layer.states[-1]["updateDownloading"])
            bridge.changed.stop()
            bridge.rescan.stop()
            layer.deleteLater()
            self.app.processEvents()

    def test_static_download_pages_show_in_page_progress(self):
        root = Path(__file__).resolve().parents[2]
        for relative in ("site/index.html", "site-eeo/index.html"):
            with self.subTest(page=relative):
                text = (root / relative).read_text(encoding="utf-8")
                for marker in (
                    'id="downloadDock"', '<progress id="downloadDockBar"',
                    'aria-label="下载进度"', "function startDownload(link)",
                    "response.body.getReader()", "new Blob(",
                    "URL.createObjectURL(blob)", "下载完成，已交给浏览器保存。",
                ):
                    self.assertIn(marker, text)
                self.assertEqual(text.count('id="downloadDock"'), 1)
                self.assertEqual(text.count("function startDownload(link)"), 1)

    def test_patch_fallback_explains_itself_and_new_attempt_resets_flag(self):
        manifest = {
            "version": "99.0.0", "size": 1000, "url": "https://example.invalid/update.zip",
            "sha256": "0" * 64, "notes": "",
        }
        patch_plan = {
            "mode": "patch", "reason": "只下载变化的文件",
            "entry": {"url": "https://example.invalid/update.patch.zip",
                      "sha256": "0" * 64, "size": 1000, "from": "1.0.0"},
        }
        cache = Path(self.tmp) / "update-cache"
        cache.mkdir()
        with patch("evetech.ui.preferences.update_cache_directory", return_value=cache), \
             patch("evetech.ui.preferences.run_job") as job:
            self.page.start_download(manifest, plan=patch_plan)
            self.page.progress.update(done=500, total=1000)
            self.page.paint_progress()
            self.assertIn("正在下载增量更新", self.page.update_status.text())
            self.page.download_ready(manifest, patch_plan, {"error": "补丁校验失败"})
            self.assertEqual(job.call_count, 2)
            self.assertFalse(self.page.update_progress.isHidden())
            self.assertIn("补丁校验失败", self.page.update_status.text())
            self.page.progress.update(done=100, total=1000)
            self.page.paint_progress()
            self.assertIn("补丁校验失败", self.page.update_status.text())
            self.assertTrue(self.page.used_fallback)
            self.page.start_download(manifest, plan=patch_plan)
            self.assertFalse(self.page.used_fallback)
            self.assertIn("正在下载增量更新", self.page.update_status.text())
            self.page.ticker.stop()
            self.page.update_progress.hide()

    def test_goose_download_progress_projects_to_glass_page(self):
        from evetech.ui.workspace import Workspace

        view = Workspace(self.win, lambda *_: None)
        goose = self.win.navigate("goose")
        goose.goose_progress.show()
        goose.goose_busy = True
        goose.paint_goose_progress("download", 256 * 1024, 1024 * 1024)
        state = view.snapshot()
        nodes = []

        def walk(node):
            if not isinstance(node, dict):
                return
            nodes.append(node)
            for child in node.get("children") or ():
                walk(child)

        walk(state.get("page", {}).get("body"))
        progress = [node for node in nodes
                    if node.get("kind") == "progress" and node.get("label") == "桌宠安装进度"]
        self.assertEqual(len(progress), 1)
        self.assertEqual((progress[0]["value"], progress[0]["max"]),
                         (256 * 1024, 1024 * 1024))
        self.assertIn("25%", goose.goose_status.text())
        goose.goose_busy = False
        goose.goose_progress.hide()

    def test_phone_transfer_page_renders_download_progress_rows(self):
        from evetech.native_transfer import PAGE_HTML

        for marker in (
            "downloads = new Map()", "function startDownload(item)",
            "function renderDownloadState(id)", "function pollDownloads()",
            'track.className = "dl-track hidden"', '?track=', "下载中 ", "下载完成 · 100%",
        ):
            self.assertIn(marker, PAGE_HTML)

    def test_generated_glass_controls_include_update_progress(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "examples" / "controls.tsx").read_text(encoding="utf-8")
        bundle = (root / "examples" / "controls.html").read_text(encoding="utf-8")
        self.assertIn('aria-label="软件更新下载进度"', source)
        self.assertIn("软件更新下载进度", bundle)

    def test_standalone_goose_setup_draws_console_progress(self):
        import goose_setup

        stream = StringIO()
        with redirect_stdout(stream):
            goose_setup.console_progress("download", 2 * 1024 * 1024, 4 * 1024 * 1024)
            goose_setup.console_progress("verify", 0, 0)
            goose_setup.console_progress("install", 0, 0)
        text = stream.getvalue()
        self.assertIn("50%", text)
        self.assertIn("2.0 / 4.0 MB", text)
        self.assertIn("Verifying official ZIP", text)
        self.assertIn("Installing Desktop Goose", text)


if __name__ == "__main__":
    unittest.main()
