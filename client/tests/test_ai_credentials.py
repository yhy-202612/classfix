import json
import sys
import tempfile
import unittest
from pathlib import Path

from evetech import ai_credentials


class CredentialVaultTest(unittest.TestCase):
    def setUp(self):
        if sys.platform != "win32":
            self.skipTest("Windows DPAPI is required")
        try:
            import win32crypt  # noqa: F401
        except ImportError:
            self.skipTest("win32crypt is not installed")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.vault = ai_credentials.CredentialVault(self.directory.name)

    def test_round_trip_and_ciphertext_only_on_disk(self):
        self.vault.set("deepseek", "sk-dpapi-secret")
        raw = self.vault.path.read_text(encoding="utf-8")
        self.assertNotIn("sk-dpapi-secret", raw)
        self.assertEqual(self.vault.load(), {"deepseek": "sk-dpapi-secret"})
        self.assertEqual(self.vault.load_errors, [])
        self.assertTrue(self.vault.delete("deepseek"))
        self.assertFalse(self.vault.path.exists())
        self.assertEqual(self.vault.load(), {})

    def test_multiple_keys_and_partial_decrypt_failure(self):
        self.vault.set("deepseek", "sk-one")
        self.vault.set("custom-1", "sk-two")
        document = json.loads(self.vault.path.read_text(encoding="utf-8"))
        document["keys"]["broken"] = "bm90LWEtZHBhcGktYmxvYg=="
        self.vault.path.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual(self.vault.load(), {"deepseek": "sk-one", "custom-1": "sk-two"})
        self.assertEqual(self.vault.load_errors, ["broken"])
        self.assertEqual(self.vault.load(), {"deepseek": "sk-one", "custom-1": "sk-two"})

    def test_malformed_file_is_rejected_without_overwriting(self):
        self.vault.path.write_text("{not-json", encoding="utf-8")
        with self.assertRaises(ai_credentials.CredentialError):
            self.vault.load()
        with self.assertRaises(ai_credentials.CredentialError):
            self.vault.set("deepseek", "sk-new")
        self.assertEqual(self.vault.path.read_text(encoding="utf-8"), "{not-json")

    def test_atomic_write_removes_temporary_file(self):
        self.vault.set("deepseek", "sk-one")
        leftovers = list(Path(self.directory.name).glob(".ai-credentials-*.tmp"))
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
