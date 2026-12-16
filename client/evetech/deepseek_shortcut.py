"""Unlock a private deployment's DeepSeek key for the current session only."""
import re
from urllib.parse import urlsplit

from .ai import AIError
from .update import install_root

HEADER = b"EveTech-DeepSeek-v1\x00"
MAX_BLOB = 512


def is_shortcut(text):
    return bool(re.fullmatch(r"[0-9]{6}", text))


def _decrypt(blob, code):
    from nacl.pwhash import argon2id
    from nacl.secret import SecretBox

    if not blob.startswith(HEADER) or len(blob) > MAX_BLOB:
        raise ValueError
    start = len(HEADER)
    end = start + argon2id.SALTBYTES
    # Fixed settings so an untrusted file cannot raise memory or time costs.
    derived = argon2id.kdf(SecretBox.KEY_SIZE, code.encode("ascii"), blob[start:end],
                           opslimit=3, memlimit=128 * 1024 * 1024)
    token = SecretBox(derived).decrypt(blob[end:]).decode("ascii")
    if not re.fullmatch(r"sk-[!-~]{8,256}", token):
        raise ValueError
    return token


def resolve_shortcut(provider, endpoint, code):
    if not is_shortcut(code):
        return code
    url = urlsplit(endpoint)
    if (provider != "deepseek" or url.scheme != "https"
            or url.netloc.lower() not in ("api.deepseek.com", "api.deepseek.com:443")
            or url.path not in ("/chat/completions", "/v1/chat/completions")
            or url.query or url.fragment):
        raise AIError("六位快捷码仅限 DeepSeek 官方接口。请选择 DeepSeek 并检查 API 地址。")
    try:
        with (install_root() / "tools" / "DeepSeek.evekey").open("rb") as stream:
            blob = stream.read(MAX_BLOB + 1)
    except FileNotFoundError:
        raise AIError("此安装未包含专用配置。请使用专用更新包或直接填写 API 密钥。") from None
    except OSError:
        raise AIError("无法读取 DeepSeek 专用配置，请检查文件权限。") from None
    try:
        return _decrypt(blob, code)
    except (ImportError, OSError, MemoryError):
        raise AIError("无法解锁专用配置，请检查安装组件和可用内存。") from None
    except Exception:
        raise AIError("快捷码不正确或专用配置已损坏。") from None
