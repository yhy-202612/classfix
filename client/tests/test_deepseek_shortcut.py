"""Exercise personal shortcuts offline with a generated test fixture."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from nacl import utils
from nacl.pwhash import argon2id
from nacl.secret import SecretBox
from PySide6.QtWidgets import QApplication

from evetech import deepseek_shortcut as shortcut
from evetech.ai import AIError
from evetech.providers import DEEPSEEK_URL, PRESETS
from evetech.ui.preferences import SettingsPage
from evetech.ui.web_controls import SettingsBridge
from tools import make_delta, release


class ShortcutTest(unittest.TestCase):
    code = "093615"
    key = "sk-local-test-only"

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        salt = utils.random(argon2id.SALTBYTES)
        derived = argon2id.kdf(SecretBox.KEY_SIZE, cls.code.encode(), salt,
                               opslimit=3, memlimit=128 * 1024 * 1024)
        cls.blob = shortcut.HEADER + salt + SecretBox(derived).encrypt(cls.key.encode())

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.file = self.root / "tools" / "DeepSeek.evekey"
        self.file.parent.mkdir()
        self.file.write_bytes(self.blob)
        self.enterContext(patch.object(shortcut, "install_root", return_value=self.root))

    def page(self, values):
        page = SettingsPage(self.app, values.copy(), lambda data: values.update(data) is None, self.root)
        self.addCleanup(page.deleteLater)
        return page

    def test_native_and_glass_first_use_and_restart(self):
        persisted = {}
        page = self.page(persisted)
        page.secret.setText(self.code)
        self.assertTrue(page.save_ai())
        self.assertEqual(page.secret.text(), "")
        self.assertEqual(page.config().token, self.key)
        page = self.page(persisted)
        with patch.dict("os.environ", clear=True):
            self.assertEqual(page.config().token, "")
            self.assertTrue(SettingsBridge.saveAI(Mock(page=page), "deepseek", DEEPSEEK_URL,
                                                   "deepseek-flash", self.code, "", ""))
        self.assertEqual(page.config().token, self.key)
        for secret in (self.key, self.code):
            self.assertNotIn(secret, str(persisted) + page.ai_status.text())
            self.assertNotIn(secret.encode(), self.blob)
        page.ai_provider.setCurrentIndex(page.ai_provider.findData("minimax-cn"))
        self.assertTrue(page.save_ai())
        self.assertEqual(page.config().token, "")

    def test_provider_page_shortcut_stays_session_only(self):
        values = {}
        page = self.page(values)
        profile = page._ai_profile("deepseek")
        self.assertTrue(page.ai_save_provider("deepseek", profile, self.code))
        self.assertEqual(page.config().token, self.key)
        public = next(item for item in page._ai_public_profiles() if item["id"] == "deepseek")
        self.assertTrue(public["has_key"])
        self.assertEqual(public["key_source"], "session")
        self.assertFalse(public["key_saved"])
        self.assertFalse((self.root / "ai-credentials.dat").exists())
        for secret in (self.key, self.code):
            self.assertNotIn(secret, str(values) + page.ai_status.text())
        reopened = self.page(values)
        self.assertEqual(reopened.config().token, "")

    def test_changed_endpoint_refused_before_decrypting(self):
        with patch.object(shortcut, "_decrypt") as decrypt:
            for name, url in (("api", DEEPSEEK_URL), ("deepseek", PRESETS["minimax-cn"][1]),
                              ("deepseek", "https://api.deepseek.com.other.invalid/chat/completions"),
                              ("deepseek", "https://api.deepseek.com:8080/chat/completions"),
                              ("deepseek", "https://api.deepseek.com/v2/messages")):
                with self.subTest(url=url), self.assertRaises(AIError):
                    shortcut.resolve_shortcut(name, url, self.code)
            decrypt.assert_not_called()

    def test_wrong_code_missing_or_corrupt_file_preserves_current_session(self):
        values = {}
        page = self.page(values)
        page.secret.setText("session-only")
        self.assertTrue(page.save_ai())
        saved = values.copy()
        page.model.setText("changed-model")
        for code, data in (("123456", self.blob), (self.code, self.blob[:-1]),
                           (self.code, b"x"*513), (self.code, None)):
            if data is None:
                self.file.unlink()
            else:
                self.file.write_bytes(data)
            page.secret.setText(code)
            self.assertFalse(page.save_ai())
            self.assertEqual(page.config().token, "session-only")
            self.assertNotIn(self.key, page.ai_status.text())
            self.assertEqual(values, saved)
        page.secret.setText("ordinary-key")
        self.assertTrue(page.save_ai())
        self.assertEqual(page.config().token, "ordinary-key")

    def test_global_save_resolves_code_and_never_saves_it_to_settings(self):
        values = {}
        page = self.page(values)
        page.secret.setText(self.code)
        with (patch.object(page, "apply_appearance"),
              patch("evetech.ui.preferences.set_startup", return_value=True)):
            page.save()
        self.assertEqual(page.config().token, self.key)
        self.assertFalse(self.code in str(values) or self.key in str(values))

    def test_normal_release_tools_refuse_private_payload(self):
        with self.assertRaisesRegex(ValueError, "Private credentials"):
            release.build_zip(self.root, self.root / "public.zip")
        with TemporaryDirectory() as base:
            for folder in (self.root, Path(base)):
                (folder / "evetech-package.json").write_text('{"version":"9.9","runtime":{"python":"3"}}')
            with self.assertRaisesRegex(ValueError, "private credentials"):
                make_delta.build(base, self.root, self.root / "deltas")
