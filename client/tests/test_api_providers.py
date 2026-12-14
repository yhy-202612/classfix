"""Offline API contract tests. No real keys or external requests."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from evetech.ai import AIConfig, AIError, analyze, ask_screenshot, validate_config
from evetech.desktop_goose import DesktopGoose
from evetech.providers import PRESETS, DEEPSEEK_URL, api_address, api_request, api_answer
from evetech.ui.preferences import SettingsPage
from evetech.ui.web_controls import SettingsBridge

MESSAGES = [{"role": "system", "content": "Use plain text."}, {"role": "user", "content": "你好"}]


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.path, self.headers, body))
        if self.path.startswith("/redirect"):
            self.send_response(307)
            self.send_header("Location", "/other/chat/completions")
            self.end_headers()
            return
        if self.path.endswith("/messages"):
            data = {"content": [{"type": "thinking", "thinking": "private"},
                                {"type": "text", "text": "answer"}], "stop_reason": "end_turn"}
        elif self.path.endswith("/responses"):
            data = {"output": [{"type": "message", "role": "assistant", "content":
                               [{"type": "output_text", "text": "answer"}]}]}
        else:
            data = {"choices": [{"finish_reason": "stop", "message": {
                "reasoning_content": "private", "content": "<think>private\nnotes</think>answer"}}]}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())


class ProvidersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        cls.server.seen = []
        cls.base = "http://127.0.0.1:%d" % cls.server.server_port
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_minimax_official_presets_and_older_model(self):
        for preset, host in (("minimax-cn", "api.minimax.cn"), ("minimax-global", "api.minimax.io")):
            _, endpoint, model = PRESETS[preset]
            self.assertEqual(endpoint, "https://%s/v1/chat/completions" % host)
            for suffix in ("", "/v1/", "/v1/chat/completions"):
                self.assertEqual(api_address("https://" + host + suffix), endpoint)
            config = AIConfig(endpoint, model, "test-key")
            headers, payload = api_request(config, MESSAGES)
            self.assertEqual(headers["Authorization"], "Bearer test-key")
            self.assertEqual(payload, {"model": "MiniMax-M4", "messages": MESSAGES,
                                       "reasoning_split": True, "reasoning_effort": "high"})
            goose = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: config)
            self.addCleanup(goose.deleteLater)
            packet = goose._configuration()
            self.assertEqual(packet["ApiHost"], host)
            self.assertNotIn("test-key", json.dumps(packet))
            self.assertEqual(goose.api.config, config)
        _, payload = api_request(AIConfig("https://api.minimaxi.com/v1/chat/completions",
                                           "MiniMax-M2.5", "test"), MESSAGES)
        self.assertTrue(payload["reasoning_split"])
        self.assertNotIn("reasoning_effort", payload)

    def test_settings_defaults_do_not_reuse_key_after_endpoint_switch(self):
        values = {}
        page = SettingsPage(self.app, values, lambda changes: True, ".")
        self.addCleanup(page.deleteLater)
        self.assertEqual((page.url.text(), page.model.text()), (DEEPSEEK_URL, "deepseek-flash"))
        page.ai_provider.setCurrentIndex(page.ai_provider.findData("minimax-cn"))
        self.assertEqual((page.url.text(), page.model.text()), PRESETS["minimax-cn"][1:])
        page.secret.setText("session-only")
        self.assertTrue(page.save_ai())
        self.assertEqual(page.config().token, "session-only")
        page.model.setText("MiniMax-M3")
        self.assertTrue(page.save_ai())
        self.assertEqual(page.config().token, "session-only")
        bridge = Mock(page=page)
        self.assertTrue(SettingsBridge.saveAI(bridge, "minimax-global", *PRESETS["minimax-global"][1:],
                                              "", "", ""))
        self.assertFalse(page.config().token)
        self.assertNotIn("session-only", str(values))
        self.assertFalse(SettingsBridge.saveAI(bridge, "api", "", "", "", "", ""))
        self.assertEqual(page.config().url, PRESETS["minimax-global"][1])

    def test_minimax_goose_wire_contract_on_both_sites(self):
        for preset in ("minimax-cn", "minimax-global"):
            _, endpoint, model = PRESETS[preset]
            config = AIConfig(endpoint, model, "fake-local-only")
            goose = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: config)
            self.addCleanup(goose.deleteLater)
            remote = Mock()
            goose._connection = remote
            packet = goose._configuration()
            question = {"kind": "chat", "session": packet["ApiSession"], "id": "test-turn", "messages": MESSAGES}
            line = json.dumps(question).encode() + b"\n"
            remote.readAll.side_effect = [line[:12], line[12:]]
            with patch("evetech.goose_api.QUrl", return_value=QUrl(self.base + "/v1/chat/completions")) as redirect:
                goose._read_output()
                goose._read_output()
                redirect.assert_called_once_with(endpoint)
                for _ in range(300):
                    QTest.qWait(10)
                    if remote.write.called:
                        break
            remote.write.assert_called_once()
            reply = json.loads(remote.write.call_args.args[0])
            self.assertEqual(reply, {"Action": "chat_reply", "ApiSession": packet["ApiSession"],
                                     "ReplyId": "test-turn", "Answer": "answer", "Deliver": True})
            _, headers, payload = self.server.seen[-1]
            self.assertEqual(headers["Authorization"], "Bearer fake-local-only")
            self.assertEqual(payload["model"], "MiniMax-M4")
            self.assertTrue(payload["reasoning_split"])
            self.assertNotIn("tools", payload)
            self.assertNotIn("thinking", payload)
            self.assertEqual(payload["messages"], MESSAGES)
            goose._close_pipe()

    def test_validation_reasoning_and_refusal(self):
        for url in ("http://remote.invalid/v1", "https://key@api.minimax.io/v1",
                    "https://a.invalid/v1?key=secret", "https://a.invalid/unknown", "https://a.invalid/v1#k"):
            with self.assertRaises(AIError):
                validate_config(AIConfig(url, "test"))
        self.assertEqual(api_address("https://api.anthropic.com"), "https://api.anthropic.com/v1/messages")
        self.assertEqual(api_address("https://api.minimax.io/anthropic"),
                         "https://api.minimax.io/anthropic/v1/messages")
        self.assertEqual(api_answer({"choices": [{"message": {"content": "<think>partial"}}]}), "")
        self.assertEqual(api_answer({"choices": [{"message": {"content": "hidden", "refusal": "no"}}]}), "")
        self.assertEqual(api_answer({"choices": [{"message": {"content": "a"}, "finish_reason": "content_filter"}]}), "")
        self.assertEqual(api_answer({"base_resp": {"status_code": 1004}, "content": "hidden"}), "")

    def test_goose_and_diagnostics_and_image_use_same_provider(self):
        config = None
        goose = DesktopGoose({"desktop_goose_enabled": "1"}, lambda: config)
        self.addCleanup(goose.deleteLater)
        responses = []
        goose.api.send = responses.append
        for path in ("/v1/chat/completions", "/v1/responses", "/v1/messages", "/redirect/chat/completions"):
            config = AIConfig(self.base + path, "test-model", "test-key")
            packet = goose._configuration()
            before = len(self.server.seen)
            responses.clear()
            event = dict(kind="chat", id="one", session=packet["ApiSession"], messages=MESSAGES)
            goose.api.handle(dict(event, session="stale"))
            goose.api.handle(event)
            for _ in range(300):
                QTest.qWait(10)
                if responses:
                    break
            self.assertTrue(responses, path)
            self.assertEqual(len(self.server.seen), before + 1)
            actual, headers, body = self.server.seen[-1]
            self.assertEqual(actual, path)
            self.assertEqual(body["model"], "test-model")
            self.assertNotIn("tools", body)
            if path.endswith("/messages"):
                self.assertEqual(headers["x-api-key"], "test-key")
                self.assertEqual(headers["anthropic-version"], "2023-06-01")
            else:
                self.assertEqual(headers["Authorization"], "Bearer test-key")
            if "redirect" in path:
                self.assertFalse(responses[0]["Deliver"])
                self.assertIn("307", responses[0]["Answer"])
                continue
            self.assertTrue(responses[0]["Deliver"])
            self.assertEqual(responses[0]["Answer"], "answer")
            self.assertEqual(analyze(config, {"volume": 2}), "answer")
            self.assertEqual(ask_screenshot(config, "解释", b"\x89PNG\r\n\x1a\n"), "answer")
            body = self.server.seen[-1][2]
            self.assertIn("不要使用标题", json.dumps(body, ensure_ascii=False))
            self.assertIn("image", json.dumps(body))
        goose._close_pipe()
        self.assertIsNone(goose.api.config)
