import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog

from evetech import ai_profiles
from evetech.ai import AIConfig
from evetech.ui.ai_service import AIProviderDialog
from evetech.ui.preferences import SettingsPage
from evetech.ui.web_controls import SettingsBridge
from evetech.ui.weblayer import JsApi


class MemoryVault:
    def __init__(self):
        self.keys = {}
        self.load_errors = []

    def load(self):
        self.load_errors = []
        return dict(self.keys)

    def set(self, provider_id, key):
        self.keys[provider_id] = key

    def delete(self, provider_id):
        return self.keys.pop(provider_id, None) is not None


def provider(name="中转站", url="https://relay.example/v1", models=None):
    profile = ai_profiles.blank_profile()
    profile.update(name=name, url=url, protocol="openai-chat", retry="transient")
    profile["models"] = models or [{
        "id": "relay-model", "name": "Relay Model", "context_window": "1M",
        "max_output_tokens": "64K", "input_types": ["text"], "reasoning": True,
        "levels": ai_profiles.default_levels(),
    }]
    return profile


class AISettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.values = {}
        self.vault = MemoryVault()
        self.enterContext(patch.dict(os.environ, {"EVETECH_AI_KEY": "", "CLASSFIX_AI_KEY": ""}))
        self.page = SettingsPage(self.app, self.values, self.save, ".",
                                 credential_vault=self.vault)
        self.addCleanup(self.page.deleteLater)

    def save(self, values):
        self.values.update(values)
        return True

    def test_new_provider_saves_secret_and_resolves_config(self):
        data = provider()
        self.assertTrue(self.page.ai_save_provider("", data, "sk-saved-secret"))
        saved = self.page.ai_profiles[-1]
        self.assertTrue(self.page.ai_profiles_mode)
        self.assertEqual(self.vault.keys.get(saved["id"]), "sk-saved-secret")
        self.assertEqual(self.page.config().token, "")
        self.assertNotIn("sk-saved-secret", repr(self.values))
        self.assertNotIn("sk-saved-secret", json.dumps(self.page.ai_public_state(), ensure_ascii=False))

        self.assertTrue(self.page.ai_select_model(saved["id"], "relay-model"))
        config = self.page.config()
        self.assertEqual((config.url, config.model, config.token, config.protocol,
                          config.max_output, config.image_input),
                         ("https://relay.example/v1/chat/completions", "relay-model",
                          "sk-saved-secret", "openai-chat", 64000, False))
        self.assertEqual((self.values["ai_url"], self.values["ai_model"]),
                         ("https://relay.example/v1/chat/completions", "relay-model"))
        public = next(item for item in self.page.ai_public_state()["providers"] if item["id"] == saved["id"])
        self.assertTrue(public["has_key"])
        self.assertTrue(public["key_saved"])
        self.assertEqual(public["key_source"], "saved")
        self.assertNotEqual(public["key_hint"], "sk-saved-secret")

        reopened = SettingsPage(self.app, self.values, lambda changes: True, ".",
                                credential_vault=self.vault)
        self.addCleanup(reopened.deleteLater)
        self.assertTrue(reopened.ai_profiles_mode)
        self.assertEqual(reopened.config().model, "relay-model")
        self.assertEqual(reopened.config().token, "sk-saved-secret")

    def test_default_vault_persists_in_data_directory(self):
        if sys.platform != "win32":
            self.skipTest("Windows DPAPI is required")
        try:
            import win32crypt  # noqa: F401
        except ImportError:
            self.skipTest("win32crypt is not installed")
        with tempfile.TemporaryDirectory() as directory:
            values = {}
            page = SettingsPage(self.app, values,
                                lambda changes: values.update(changes) is None, directory)
            self.addCleanup(page.deleteLater)
            self.assertTrue(page.ai_save_provider("", provider(), "sk-default-vault"))
            saved = page.ai_profiles[-1]
            self.assertTrue(page.ai_select_model(saved["id"], "relay-model"))
            vault_path = Path(directory) / "ai-credentials.dat"
            self.assertTrue(vault_path.exists())
            self.assertNotIn("sk-default-vault", vault_path.read_text(encoding="utf-8"))
            reopened = SettingsPage(self.app, values, lambda changes: True, directory)
            self.addCleanup(reopened.deleteLater)
            self.assertEqual(reopened.config().token, "sk-default-vault")

    def test_failed_profile_commit_rolls_back_saved_key(self):
        with patch.object(self.page, "_ai_commit", return_value=False):
            self.assertFalse(self.page.ai_save_provider("", provider(), "sk-rollback-secret"))
        self.assertEqual(self.vault.keys, {})
        self.assertFalse(any(p["name"] == "中转站" for p in self.page.ai_profiles))

    def test_changing_endpoint_drops_saved_key(self):
        self.assertTrue(self.page.ai_save_provider("", provider(), "sk-first-secret"))
        saved = self.page.ai_profiles[-1]
        self.assertTrue(self.page.ai_select_model(saved["id"], "relay-model"))
        changed = provider(url="https://relay2.example/v1")
        changed["id"] = saved["id"]
        changed["models"][0]["id"] = "relay-model"
        with patch("evetech.ui.preferences.resolve_shortcut", side_effect=lambda _p, _u, value: value):
            self.assertTrue(self.page.ai_save_provider(saved["id"], changed, ""))
        self.assertEqual(self.page.config().token, "")
        self.assertNotIn(saved["id"], self.vault.keys)
        public = next(item for item in self.page._ai_public_profiles() if item["id"] == saved["id"])
        self.assertFalse(public["has_key"])

    def test_clear_saved_key_keeps_provider_and_survives_restart(self):
        self.assertTrue(self.page.ai_save_provider("", provider(), "sk-clear-secret"))
        saved = self.page.ai_profiles[-1]
        self.assertTrue(self.page.ai_select_model(saved["id"], "relay-model"))
        self.assertTrue(self.page.ai_save_provider(saved["id"], provider(), "", clear_key=True))
        self.assertNotIn(saved["id"], self.vault.keys)
        self.assertEqual(self.page.config().token, "")
        public = next(item for item in self.page._ai_public_profiles() if item["id"] == saved["id"])
        self.assertFalse(public["has_key"])
        reopened = SettingsPage(self.app, self.values, lambda changes: True, ".",
                                credential_vault=self.vault)
        self.addCleanup(reopened.deleteLater)
        self.assertEqual(reopened.config().token, "")
        self.assertTrue(reopened._ai_profile(saved["id"])["models"])

    def test_editing_without_key_keeps_saved_key(self):
        self.assertTrue(self.page.ai_save_provider("", provider(), "sk-keep-secret"))
        saved = self.page.ai_profiles[-1]
        self.assertTrue(self.page.ai_select_model(saved["id"], "relay-model"))
        changed = provider(name="中转站（改名）")
        changed["id"] = saved["id"]
        self.assertTrue(self.page.ai_save_provider(saved["id"], changed, ""))
        self.assertEqual(self.vault.keys.get(saved["id"]), "sk-keep-secret")
        self.assertEqual(self.page.config().token, "sk-keep-secret")

    def test_delete_active_provider_falls_back(self):
        self.assertTrue(self.page.ai_save_provider("", provider(), "sk-first-secret"))
        saved = self.page.ai_profiles[-1]
        self.assertTrue(self.page.ai_select_model(saved["id"], "relay-model"))
        self.assertTrue(self.page.ai_delete_provider(saved["id"]))
        self.assertNotIn(saved["id"], self.vault.keys)
        self.assertNotEqual(self.page.ai_active["provider"], saved["id"])
        self.assertEqual(self.page.ai_active["provider"], "deepseek")
        self.assertEqual(self.page.config().provider, "api")
        self.assertEqual(self.page.config().model, "deepseek-flash")
        profile = self.page._ai_profile("deepseek")
        self.assertTrue(profile)

    def test_discovery_uses_draft_and_reports_models_without_saving(self):
        draft = provider()
        before = len(self.page.ai_profiles)
        with patch("evetech.ui.preferences.available_models",
                   return_value=[{"id": "new-model", "name": "New Model"}]) as fetch:
            result = self.page.ai_discover_models("", draft, "sk-draft-secret")
        self.assertTrue(result["ok"])
        self.assertEqual(result["models"], [{"id": "new-model", "name": "New Model"}])
        self.assertIn("找到 1 个可用模型", self.page.ai_status.text())
        config = fetch.call_args.args[0]
        self.assertEqual(config.protocol, "openai-chat")
        self.assertEqual(config.token, "sk-draft-secret")
        self.assertEqual(len(self.page.ai_profiles), before)

    def test_bridge_provider_command_returns_message(self):
        bridge = SettingsBridge(self.page, self.page)
        api = JsApi(bridge)
        payload = json.dumps(["", provider(name="桥接提供商"), "sk-bridge-secret", False])
        result = api.invoke("saveAIProvider", payload)
        self.assertIn("ok", result)
        self.assertTrue(result["ok"]["ok"])
        self.assertIn("message", result["ok"])
        self.assertIn("桥接提供商", [p["name"] for p in self.page.ai_profiles])
        saved = next(p for p in self.page.ai_profiles if p["name"] == "桥接提供商")
        self.assertEqual(self.vault.keys.get(saved["id"]), "sk-bridge-secret")
        payload = json.dumps([saved["id"], provider(name="桥接提供商"), "", True])
        result = api.invoke("saveAIProvider", payload)
        self.assertTrue(result["ok"]["ok"])
        self.assertNotIn(saved["id"], self.vault.keys)

    def test_native_dialog_can_add_a_provider(self):
        dialog = AIProviderDialog(self.page, self.page)
        dialog.name_edit.setText("界面添加提供商")
        dialog.template.setCurrentIndex(dialog.template.findData("deepseek"))
        dialog.name_edit.setText("界面添加提供商")
        dialog.key_edit.setText("sk-dialog-secret")
        dialog.save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        added = self.page._ai_profile(self.page.ai_profiles[-1]["id"])
        self.assertEqual(added["name"], "界面添加提供商")
        self.assertTrue(added["models"])
        self.assertEqual(self.vault.keys.get(added["id"]), "sk-dialog-secret")

    def test_native_dialog_can_clear_saved_key(self):
        self.assertTrue(self.page.ai_save_provider("", provider(), "sk-native-clear"))
        saved = self.page.ai_profiles[-1]
        dialog = AIProviderDialog(self.page, self.page, profile_id=saved["id"])
        self.assertFalse(dialog.clear_key_button.isHidden())
        dialog.mark_key_clear()
        self.assertEqual(dialog.key_hint.text(), "保存后会清除已保存的 API 密钥。")
        dialog.save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertNotIn(saved["id"], self.vault.keys)


if __name__ == "__main__":
    unittest.main()
