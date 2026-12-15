"""Opt-in DeepSeek aliases in the current user's Windows Credential Manager."""

from hashlib import sha256
import re
from urllib.parse import urlsplit

from .ai import AIError


def is_shortcut(text):
    return bool(re.fullmatch(r"[0-9]{6}", text))


def _target(code):
    # This is a lookup alias, not an authentication mechanism.
    return "EveTech/DeepSeek/" + sha256(code.encode("ascii")).hexdigest()[:24]


def _read(target):
    import pywintypes
    import win32cred

    try:
        item = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror == 1168:  # ERROR_NOT_FOUND
            return None
        raise
    return item["CredentialBlob"].decode("utf-16-le")


def _write(target, key):
    import win32cred

    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC,
        "TargetName": target,
        "UserName": "DeepSeek",
        "CredentialBlob": key,
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
    }, 0)


def resolve_shortcut(provider, endpoint, code, prompt):
    if not is_shortcut(code):
        return code
    # Only accept the exact official service, even if a preset's URL was edited.
    url = urlsplit(endpoint)
    if (provider != "deepseek" or url.scheme != "https"
            or url.netloc.lower() not in ("api.deepseek.com", "api.deepseek.com:443")
            or url.path not in ("/chat/completions", "/v1/chat/completions")
            or url.query or url.fragment):
        raise AIError("六位快捷码仅限 DeepSeek 官方接口。请选择 DeepSeek 并检查 API 地址。")
    target = _target(code)
    try:
        key = _read(target)
    except Exception:
        raise AIError("无法读取 Windows 凭据，请检查凭据管理器或直接填写 API 密钥。") from None
    bind = key is None
    if bind:
        key = prompt()
        if key is None:
            raise AIError("已取消绑定，原设置未更改。")
        key = key.strip()
    if not re.fullmatch(r"sk-[!-~]{8,256}", key):
        raise AIError("请检查 DeepSeek 密钥格式，密钥应以 sk- 开头。")
    if bind:
        try:
            _write(target, key)
        except Exception:
            raise AIError("无法保存 Windows 凭据。可直接填写密钥，仅本次运行有效。") from None
    return key
