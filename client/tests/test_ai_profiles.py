import json
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from evetech import ai_profiles
from evetech.ai import AIConfig, AIError, analyze, ask_screenshot, available_models
from evetech.providers import api_endpoint, api_request, models_address


class CatalogHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get("Authorization"), self.headers.get("x-api-key")))
        self.respond(self.server.models_payload)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.posts += 1
        if self.server.fail_first and self.server.posts == 1:
            self.respond({"error": "busy"}, status=503)
            return
        self.respond({"choices": [{"message": {"content": "好的。"}}]})

    def respond(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def catalog_fixture(models_payload, fail_first=False):
    class Server(ThreadingHTTPServer):
        daemon_threads = True

    server = Server(("127.0.0.1", 0), CatalogHandler)
    server.requests = []
    server.models_payload = models_payload
    server.fail_first = fail_first
    server.posts = 0
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


class ProfileDataTest(unittest.TestCase):
    def test_legacy_settings_migrate_to_working_profiles(self):
        profiles, active = ai_profiles.load({})
        self.assertEqual([(profile["origin"], [m["id"] for m in profile["models"]])
                          for profile in profiles], [("deepseek", ["deepseek-flash"])])
        self.assertEqual(active, {"provider": "deepseek", "model": "deepseek-flash"})
        self.assertFalse(ai_profiles.public_profile(profiles[0])["custom"])

        profiles, active = ai_profiles.load({
            "ai_url": "https://relay.example/v1/chat/completions", "ai_model": "relay-model"})
        self.assertEqual(profiles[0]["origin"], "custom")
        self.assertEqual(profiles[0]["protocol"], "openai-chat")
        self.assertEqual(active["model"], "relay-model")
        self.assertTrue(ai_profiles.public_profile(profiles[0])["custom"])

        profiles, active = ai_profiles.load({
            "ai_provider": "ollama", "ollama_url": "http://127.0.0.1:11434", "ollama_model": "vision:7b"})
        self.assertEqual(profiles[0]["protocol"], "ollama")
        self.assertEqual(active, {"provider": "ollama", "model": "vision:7b"})

        profiles, active = ai_profiles.load({
            "ai_url": "https://api.minimax.cn/v1/chat/completions", "ai_model": "MiniMax-M3"})
        self.assertEqual(profiles[0]["origin"], "minimax-cn")
        self.assertIn("MiniMax-M4", [model["id"] for model in profiles[0]["models"]])
        self.assertEqual(active["model"], "MiniMax-M3")

    def test_saved_profiles_round_trip_without_secret_fields(self):
        profiles, active = ai_profiles.load({})
        profiles[0]["models"][0]["reasoning"] = True
        profiles[0]["models"][0]["levels"] = ai_profiles.default_levels()
        patch = ai_profiles.save_patch(profiles, active)
        self.assertNotIn("api_key", patch["ai_profiles"])
        loaded, loaded_active = ai_profiles.load(patch)
        self.assertEqual(loaded, profiles)
        self.assertEqual(loaded_active, active)
        self.assertEqual(ai_profiles.current_model(loaded[0], loaded_active)["id"], active["model"])

    def test_catalog_and_validation_cover_model_metadata(self):
        profile = ai_profiles.blank_profile()
        profile.update(name="中转站", protocol="openai-responses", url="https://relay.example/v1",
                       retry="transient")
        model = ai_profiles._model("gpt-test", "GPT Test", context_window="1M",
                                   max_output_tokens="128K", input_types=["text", "image"],
                                   reasoning=True, levels=ai_profiles.default_levels())
        profile["models"] = [model]
        self.assertTrue(ai_profiles.validate_profile(profile))
        self.assertEqual(api_endpoint(profile["url"], profile["protocol"]),
                         "https://relay.example/v1/responses")
        self.assertEqual(models_address("https://api.anthropic.com", "anthropic-messages"),
                         "https://api.anthropic.com/v1/models")

        for change in (
            {"url": "https://relay.example/v1/chat/completions"},
            {"models": [{**model, "input_types": []}]},
            {"models": [{**model, "id": "x"}, {**model, "id": "x"}]},
            {"models": [{**model, "levels": [{"level": "off", "value": "关闭思考"}]}]},
            {"models": [{**model, "levels": [{"level": "low", "value": ""}]}]},
            {"models": [{**model, "context_window": "1.5M"}]},
        ):
            bad = {**profile, **change}
            with self.subTest(change=change), self.assertRaises(ai_profiles.ProfileError):
                ai_profiles.validate_profile(bad)

    def test_token_counts_mask_and_model_merge(self):
        self.assertEqual(ai_profiles.parse_token_count("128K"), 128000)
        self.assertEqual(ai_profiles.parse_token_count("1M"), 1000000)
        self.assertIsNone(ai_profiles.parse_token_count(""))
        with self.assertRaises(ai_profiles.ProfileError):
            ai_profiles.parse_token_count("0")
        self.assertEqual(ai_profiles.mask_key("sk-1234567890abcd").count("…"), 1)

        profile = ai_profiles.blank_profile()
        profile["models"] = [ai_profiles._model("existing", "Existing Model",
                                                 context_window="32K", input_types=["text"])]
        added = ai_profiles.merge_models(profile, [
            {"id": "existing", "name": "Replacement name", "context_window": "1M"},
            {"id": "new", "name": "New", "max_tokens": "64K", "input": ["text", "image"]},
            {"id": "new", "name": "Duplicate"},
        ])
        self.assertEqual([model["id"] for model in added], ["new"])
        self.assertEqual(profile["models"][0]["name"], "Existing Model")
        self.assertEqual(profile["models"][0]["context_window"], "32K")
        self.assertEqual(profile["models"][1]["max_output_tokens"], "64K")
        self.assertEqual(profile["models"][1]["input_types"], ["text", "image"])

    def test_active_config_resolves_protocol_and_capabilities(self):
        profile = ai_profiles.blank_profile()
        profile.update(name="中转站", protocol="openai-chat", url="https://relay.example/v1",
                       retry="transient")
        model = ai_profiles._model("gpt-test", "GPT Test", max_output_tokens="64K",
                                   input_types=["text"])
        config = ai_profiles.active_config(profile, model, "session-token")
        self.assertEqual((config.url, config.protocol, config.max_output, config.image_input, config.retry),
                         ("https://relay.example/v1/chat/completions", "openai-chat", 64000,
                          False, "transient"))
        profile.update(protocol="anthropic-messages", url="https://gateway.example")
        config = ai_profiles.active_config(profile, model, "session-token")
        self.assertEqual(config.url, "https://gateway.example/v1/messages")

        profiles, active = ai_profiles.load({
            "ai_provider": "ollama", "ollama_url": "http://127.0.0.1:11434", "ollama_model": "qwen"})
        config = ai_profiles.active_config(profiles[0], profiles[0]["models"][0])
        self.assertTrue(config.is_ollama)

    def test_available_models_and_request_protocol_capabilities(self):
        server, thread = catalog_fixture({"data": [
            {"id": "gpt-x", "name": "GPT X", "context_length": 128000, "input": ["text"]},
            {"id": "gpt-y"},
        ]})
        base = "http://127.0.0.1:%d" % server.server_port
        try:
            models = available_models(AIConfig(base + "/v1", "", "secret-test", protocol="openai-chat"))
            self.assertEqual([model["id"] for model in models], ["gpt-x", "gpt-y"])
            self.assertEqual(models[0]["name"], "GPT X")
            self.assertEqual(models[0]["context_window"], "128000")
            self.assertEqual(models[0]["input_types"], ["text"])
            self.assertEqual(server.requests[-1][0], "/v1/models")
            self.assertEqual(server.requests[-1][1], "Bearer secret-test")

            headers, payload = api_request(
                AIConfig(base + "/v1", "gpt-x", "secret-test", protocol="openai-chat",
                         max_output=32000, reasoning_effort="high"),
                [{"role": "user", "content": "hi"}])
            self.assertEqual(headers["Authorization"], "Bearer secret-test")
            self.assertEqual(payload["max_tokens"], 32000)
            self.assertEqual(payload["reasoning_effort"], "high")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_transient_retry_and_missing_image_capability(self):
        server, thread = catalog_fixture({}, fail_first=True)
        base = "http://127.0.0.1:%d" % server.server_port
        try:
            config = AIConfig(base + "/v1", "test", "secret", protocol="openai-chat", retry="transient")
            self.assertEqual(analyze(config, {"volume": 40}), "好的。")
            self.assertEqual(server.posts, 2)
            server.posts = 0
            server.fail_first = True
            with self.assertRaises(AIError):
                analyze(AIConfig(base + "/v1", "test", "secret", protocol="openai-chat", retry="none"),
                        {"volume": 40})
            self.assertEqual(server.posts, 1)
            with self.assertRaisesRegex(AIError, "图片"):
                ask_screenshot(AIConfig(base + "/v1", "test", image_input=False), "这是什么？",
                               b"\x89PNG\r\n\x1a\n" + b"x" * 20)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
