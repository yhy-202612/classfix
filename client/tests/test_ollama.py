import base64
import json
import os
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from evetech import cloud
from evetech.ai import AIConfig, AIError, analyze, ask_screenshot, ollama_models, validate_config
from evetech.desktop_goose import DesktopGoose
from evetech.model import Report
from evetech.storage import Store
from evetech.ui.preferences import AnalysisDialog, SettingsPage


VISION = "vision-fixture:latest"
TEXT = "text-fixture:latest"
TEXT_REPLY = "Subtract 6 from both sides. Then divide both sides by 2."
IMAGE_REPLY = "The circled area contains the item to check."


class OllamaHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def respond(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get("Authorization"), None))
        if self.path != "/api/tags":
            self.send_error(404)
            return
        self.respond({"models": self.server.models})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers.get("Authorization"), data))
        if self.path == "/api/show":
            model = data["model"]
            if model == "forwarded":
                self.respond({"remote_model": "some-cloud-model"})
            elif model == "redirected":
                self.send_response(307)
                self.send_header("Location", "/api/chat")
                self.end_headers()
            else:
                self.respond({"capabilities": ["completion", "vision"] if model == VISION else ["completion"]})
        elif self.path == "/api/chat":
            message = data["messages"][-1]
            self.respond({"done": True, "message": {
                "content": IMAGE_REPLY if message.get("images") else TEXT_REPLY,
                "thinking": "The UI should only show the final answer.",
            }})
        else:
            self.send_error(404)


@contextmanager
def ollama_fixture():
    with ThreadingHTTPServer(("127.0.0.1", 0), OllamaHandler) as server:
        server.requests = []
        server.models = [
            {"name": VISION, "capabilities": ["completion", "vision"]},
            {"model": TEXT},
            {"name": "embedding-fixture:latest", "capabilities": ["embedding"]},
            {"name": "model-from-cloud:latest", "remote_host": "https://ollama.com"},
            {"name": "fixture:cloud"},
        ]
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", server
        finally:
            server.shutdown()
            thread.join(timeout=2)


class OllamaTest(unittest.TestCase):
    def test_local_diagnostic_and_image_requests_use_native_api_without_key_or_proxy(self):
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X/wQAAAAASUVORK5CYII=")
        with ollama_fixture() as (url, server), patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:1", "no_proxy": ""}):
            self.assertEqual(list(ollama_models(url)), [TEXT, VISION])
            config = AIConfig(url, VISION, "existing-provider-key", provider="ollama")
            self.assertEqual(analyze(config, {"volume": 40}), TEXT_REPLY)
            self.assertEqual(ask_screenshot(config, "What is circled?", png), IMAGE_REPLY)

        self.assertTrue(all(key is None for _, key, _ in server.requests))
        diagnostic, vision = [body for path, _, body in server.requests if path == "/api/chat"]
        self.assertEqual(json.loads(diagnostic["messages"][-1]["content"]), {"volume": 40})
        self.assertEqual(vision["messages"][-1], {
            "role": "user", "content": "What is circled?", "images": [base64.b64encode(png).decode()],
        })
        self.assertEqual(vision["model"], VISION)
        self.assertIs(vision["stream"], False)

    def test_incompatible_missing_and_forwarded_models_are_checked_before_sending_content(self):
        with ollama_fixture() as (url, server):
            server.models.extend({"name": name} for name in ("forwarded", "redirected"))
            for model, error in ((TEXT, "只接受文字"), ("forwarded", "本机模型"),
                                 ("redirected", "307"), ("missing", "不在")):
                with self.subTest(model=model), self.assertRaisesRegex(AIError, error):
                    ask_screenshot(AIConfig(url, model, provider="ollama"), "Private question", b"\x89PNG\r\n\x1a\n")
            self.assertFalse(any(path == "/api/chat" for path, _, _ in server.requests))
            self.assertTrue(all(not body or "messages" not in body for _, _, body in server.requests))
        for address in ("http://example.test:11434", "http://127.0.0.1:0", "http://127.0.0.1:11434/api",
                        "http://127.0.0.1@elsewhere", "http://localhost:99999"):
            with self.subTest(address=address), self.assertRaisesRegex(AIError, "本机 HTTP 地址"):
                validate_config(AIConfig(address, TEXT, provider="ollama"))


class OllamaSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_settings_load_discover_save_and_keep_legacy_api(self):
        with TemporaryDirectory() as root, ollama_fixture() as (url, server):
            store = Store(Path(root))
            old = {"ai_url": "https://api.deepseek.com/chat/completions", "ai_model": "deepseek-flash"}
            store.update_settings(old)
            settings = SettingsPage(self.app, store.settings(), lambda data: store.update_settings(data) is None, root)
            self.addCleanup(settings.deleteLater)
            self.assertEqual(settings.config().provider, "api")
            settings.ai_provider.setCurrentIndex(settings.ai_provider.findData("ollama"))
            settings.ollama_url.setText(url)
            settings.ollama_refresh.click()
            for _ in range(100):
                if settings.ollama_refresh.isEnabled():
                    break
                QTest.qWait(20)
            index = settings.ollama_model.findData(VISION)
            self.assertGreaterEqual(index, 0)
            settings.ollama_model.setCurrentIndex(index)
            settings.secret.setText("session-key")
            settings.save_ai()
            saved = store.settings()
            self.assertEqual({key: saved[key] for key in old}, old)
            self.assertNotIn("session-key", str(saved))
            config = AIConfig.from_settings(saved, "session-key")
            self.assertEqual((config.provider, config.url, config.model, config.token), ("ollama", url, VISION, ""))
            goose = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: config, parent=settings)
            packet = goose._configuration()
            self.assertEqual((packet["UseOllama"], packet["OllamaModel"], packet["Token"]), (True, VISION, ""))
            self.assertEqual([path for path, _, _ in server.requests], ["/api/tags"])

    def test_diagnostic_defaults_to_ollama_even_with_an_account(self):
        config = AIConfig("http://127.0.0.1:11434", TEXT, provider="ollama")
        account = cloud.Account(token="fixture", points=4)
        dialog = AnalysisDialog(None, config, Report("audio", "声音诊断", []), "pending", account=account)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.channel.currentData(), "ollama")
        dialog.channel.setCurrentIndex(dialog.channel.findData("cloud"))
        account.points = 3
        dialog.cloud_finished((True, {"cost": 1, "advice": "检查音量"}))
        self.assertIn("3 积分", dialog.channel.currentText())
        self.assertIn(TEXT, dialog.channel.itemText(dialog.channel.findData("ollama")))
