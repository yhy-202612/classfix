"""Use a test vault only. Never touch a developer's credentials."""
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from evetech import deepseek_shortcut as shortcut
from evetech.ai import AIError
from evetech.providers import DEEPSEEK_URL, PRESETS
from evetech.ui.preferences import SettingsPage
from evetech.ui.web_controls import SettingsBridge


class ShortcutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def page(self, values):
        page = SettingsPage(self.app, values.copy(), lambda data: values.update(data) is None, ".")
        self.addCleanup(page.deleteLater)
        return page

    def test_glass_recalls_binding_after_restart_and_does_not_forward_it(self):
        persisted, vault = {}, {}
        code, key = "093615", "sk-local-test-only"
        with (patch.object(shortcut, "_read", vault.get),
              patch.object(shortcut, "_write", vault.__setitem__)):
            page = self.page(persisted)
            page.secret.setText(code)
            with patch.object(page, "_prompt_deepseek", return_value=key) as prompt:
                self.assertTrue(page.save_ai())
                prompt.assert_called_once()
            self.assertEqual(page.secret.text(), "")
            self.assertEqual(page.config().token, key)
            page = self.page(persisted)
            with (patch.object(page, "_prompt_deepseek") as prompt, patch.dict("os.environ", clear=True)):
                self.assertEqual(page.config().token, "")
                self.assertTrue(SettingsBridge.saveAI(Mock(page=page), "deepseek", DEEPSEEK_URL,
                                                       "deepseek-flash", code, "", ""))
                prompt.assert_not_called()
            self.assertEqual(page.config().token, key)
            for secret in (key, code):
                self.assertNotIn(secret, str(persisted) + page.ai_status.text())
            page.ai_provider.setCurrentIndex(page.ai_provider.findData("minimax-cn"))
            self.assertTrue(page.save_ai())
            self.assertEqual(page.config().token, "")

    def test_changed_endpoint_refused_before_vault_access(self):
        with patch.object(shortcut, "_read") as read:
            for name, url in (("api", DEEPSEEK_URL), ("deepseek", PRESETS["minimax-cn"][1]),
                              ("deepseek", "https://api.deepseek.com.other.invalid/chat/completions"),
                              ("deepseek", "https://api.deepseek.com:8080/chat/completions"),
                              ("deepseek", "https://api.deepseek.com/v2/messages")):
                with self.subTest(url=url), self.assertRaises(AIError):
                    shortcut.resolve_shortcut(name, url, "093615", Mock())
            read.assert_not_called()

    def test_failed_binding_preserves_current_session_and_settings(self):
        values = {}
        page = self.page(values)
        page.secret.setText("session-only")
        self.assertTrue(page.save_ai())
        saved = values.copy()
        page.secret.setText("093615")
        page.model.setText("changed-model")
        with (patch.object(shortcut, "_read", return_value=None),
              patch.object(page, "_prompt_deepseek", side_effect=[None, "bad", "sk-example-key"]),
              patch.object(shortcut, "_write", side_effect=OSError("sk-example-key")) as write):
            for _ in range(3):
                self.assertFalse(page.save_ai())
                self.assertEqual(page.config().token, "session-only")
                self.assertNotIn("sk-example-key", page.ai_status.text())
                self.assertEqual(values, saved)
            write.assert_called_once()

    def test_global_save_resolves_code_and_never_saves_it_to_settings(self):
        values = {}
        page = self.page(values)
        page.secret.setText("093615")
        with (patch.object(shortcut, "_read", return_value="sk-local-only"),
              patch.object(page, "apply_appearance"),
              patch("evetech.ui.preferences.set_startup", return_value=True)):
            page.save()
        self.assertEqual(page.config().token, "sk-local-only")
        self.assertFalse("093615" in str(values) or "sk-local-only" in str(values))
