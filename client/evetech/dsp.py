"""Install the packaged stereo effect in the host's stable plugin directory."""
import base64
import hashlib
import os
from pathlib import Path
import tempfile
import zlib

from .equalizer import DSP_LIBRARY


def _plugin_dir():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\EqualizerAPO") as key:
        root = Path(winreg.QueryValueEx(key, "InstallPath")[0])
    if not root.is_absolute() or not (root / "EqualizerAPO.dll").is_file():
        raise OSError("未找到有效的音效安装目录，请修复安装后重试。")
    return root / "VSTPlugins"


def _payload():
    try:
        from ._dsp_binary import DATA, SHA256
    except ImportError as error:
        raise OSError("未找到实时音效组件。请重新安装完整版本，或在源码目录构建音效组件。") from error
    try:
        data = zlib.decompress(base64.b64decode(DATA, validate=True))
    except (ValueError, zlib.error) as error:
        raise OSError("实时音效组件已损坏，请重新安装。") from error
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise OSError("实时音效组件校验失败。")
    return data


def _shell_copy(source, dest):
    # Let Windows handle protected Program Files directories and UAC.
    import ctypes
    from ctypes import wintypes as w

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", w.HWND), ("op", w.UINT), ("src", w.LPCWSTR),
                    ("dst", w.LPCWSTR), ("flags", w.WORD), ("aborted", w.BOOL),
                    ("mapping", w.LPVOID), ("title", w.LPCWSTR)]

    operation = Operation(None, 2, str(source) + "\0", str(dest) + "\0", 0x0200)
    copy = ctypes.WinDLL("shell32").SHFileOperationW
    copy.argtypes = [ctypes.POINTER(Operation)]
    copy.restype = ctypes.c_int
    if copy(ctypes.byref(operation)) or operation.aborted:
        raise OSError("未能复制实时音效组件。请允许 Windows 写入插件目录后重试。")


def ensure_installed():
    # Only called after confirmation, never during startup or profile import.
    data = _payload()
    folder = _plugin_dir()
    dest = folder / DSP_LIBRARY
    if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)() or dest.is_symlink():
        raise OSError("插件目录或文件是链接，已停止安装。")
    if not dest.exists():
        with tempfile.TemporaryDirectory() as tmp:
            staged = Path(tmp) / DSP_LIBRARY
            staged.write_bytes(data)
            _shell_copy(staged, dest)
    if not dest.is_file() or dest.stat().st_size != len(data) or dest.read_bytes() != data:
        raise OSError(f"音效组件缺失或版本不符，已停止写入。请检查 {dest}。")
