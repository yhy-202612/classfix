"""DPAPI-protected storage for API keys that the user explicitly saves.

The vault lives next to the other EveTech user data. Keys are encrypted with
Windows DPAPI for the current Windows user and are never stored as plaintext in
the settings database, logs, source tree or release package.
"""

from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path

FILENAME = "ai-credentials.dat"
DOCUMENT_VERSION = 1
PROTECTION_DESCRIPTION = "EveTech AI provider key"
PROTECTION_ENTROPY = b"EveTech.AI.credentials.v1"


class CredentialError(Exception):
    """A saved key could not be read, written or removed."""


def _protect(secret):
    try:
        import win32crypt
    except ImportError as error:
        raise CredentialError("当前系统不支持 Windows 数据保护，无法保存 API 密钥。") from error
    try:
        return win32crypt.CryptProtectData(secret.encode("utf-8"), PROTECTION_DESCRIPTION,
                                           PROTECTION_ENTROPY, None, None, 0)
    except Exception as error:
        raise CredentialError("Windows 无法加密 API 密钥，请稍后重试。") from error


def _unprotect(blob):
    try:
        import win32crypt
    except ImportError as error:
        raise CredentialError("当前系统不支持 Windows 数据保护，无法读取 API 密钥。") from error
    try:
        decoded = base64.b64decode(blob.encode("ascii"), validate=True)
        _description, raw = win32crypt.CryptUnprotectData(decoded, PROTECTION_ENTROPY, None, None, 0)
        return raw.decode("utf-8")
    except Exception as error:
        raise CredentialError("已保存的 API 密钥无法解密，请重新填写。") from error


class CredentialVault:
    """One DPAPI-secured file mapping provider ids to API keys."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / FILENAME
        self.load_errors = []

    def _read_document(self):
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"version": DOCUMENT_VERSION, "keys": {}}
        except OSError as error:
            raise CredentialError("无法读取已保存的 API 密钥，请检查数据目录权限。") from error
        try:
            document = json.loads(raw)
        except ValueError as error:
            raise CredentialError("已保存的 API 密钥文件格式不正确。") from error
        keys = document.get("keys") if isinstance(document, dict) else None
        if (not isinstance(document, dict) or document.get("version") != DOCUMENT_VERSION
                or not isinstance(keys, dict)
                or any(not isinstance(key, str) or not isinstance(value, str)
                       for key, value in keys.items())):
            raise CredentialError("已保存的 API 密钥文件格式不正确。")
        return document

    def _write_document(self, document):
        temporary = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
            handle, temporary = tempfile.mkstemp(prefix=".ai-credentials-", suffix=".tmp",
                                                 dir=self.directory)
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary = None
        except OSError as error:
            raise CredentialError("无法保存 API 密钥，请检查数据目录写入权限。") from error
        finally:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

    def load(self):
        document = self._read_document()
        keys = {}
        self.load_errors = []
        for provider_id, blob in document["keys"].items():
            try:
                keys[provider_id] = _unprotect(blob)
            except CredentialError:
                self.load_errors.append(provider_id)
        return keys

    def set(self, provider_id, key):
        if not isinstance(provider_id, str) or not provider_id or len(provider_id) > 200:
            raise CredentialError("提供商 ID 无效，无法保存 API 密钥。")
        if not isinstance(key, str) or not key:
            raise CredentialError("API 密钥为空，无法保存。")
        document = self._read_document()
        document["keys"][provider_id] = base64.b64encode(_protect(key)).decode("ascii")
        self._write_document(document)

    def delete(self, provider_id):
        document = self._read_document()
        if provider_id not in document["keys"]:
            return False
        del document["keys"][provider_id]
        if document["keys"]:
            self._write_document(document)
        else:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            except OSError as error:
                raise CredentialError("无法删除已保存的 API 密钥，请检查数据目录写入权限。") from error
        return True
