"""Opt-in, per-user installation of the frozen Windows application."""

import ctypes
import json
import os
import shutil
import stat
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from . import VERSION
from .update import PACKAGE_META


EXE_NAME = "EveTech.exe"
_BUNDLE_DIRS = ("_internal", "examples", "licenses", "tools", "wallpapers")
_PROGRAM_FILES = ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")


def user_programs_directory():
    local = Path(os.environ.get("LOCALAPPDATA") or ".")
    if not local.is_absolute():
        raise OSError("Windows 没有提供有效的当前用户程序目录。")
    return local / "Programs"


def installation_offer():
    """Return (source, destination) only for a normal packaged Windows launch."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    if "--background" in sys.argv or "--smoke-test" in sys.argv or "--play-video" in sys.argv:
        return None
    executable = Path(sys.executable)
    if executable.name.casefold() != EXE_NAME.casefold():
        return None
    source = executable.parent.resolve()
    destination = user_programs_directory() / "EveTech"
    standard = [destination]
    for key in _PROGRAM_FILES:
        root = Path(os.environ.get(key) or ".")
        if root.is_absolute():
            standard.append(root / "EveTech")
    if any(source == directory.resolve() for directory in standard):
        return None
    return source, destination


def _check_entry(path, *, directory):
    mode = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (not expected(mode.st_mode)
            or getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError(f"安装路径含链接或不支持的文件类型：{path}")


def _copy_file(source, target):
    # Use Windows' native copy so Zone.Identifier and other alternate streams
    # are preserved, rather than silently unblocking files via a byte-only copy.
    if sys.platform == "win32":
        from ctypes import wintypes

        copy = ctypes.WinDLL("kernel32", use_last_error=True).CopyFileW
        copy.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.BOOL)
        copy.restype = wintypes.BOOL
        if not copy(str(source), str(target), True):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        with source.open("rb") as reader, target.open("xb") as writer:
            shutil.copyfileobj(reader, writer)


def _copy_directory(source, target):
    _check_entry(source, directory=True)
    target.mkdir()
    for entry in source.iterdir():
        path = target / entry.name
        if entry.is_dir():
            _copy_directory(entry, path)
        else:
            _check_entry(entry, directory=False)
            _copy_file(entry, path)


def install_package(source, destination):
    """Stage the app payload next to the destination and publish it all at once.

    Never replace an existing installation, touch application data, or remove
    the original program. Windows rename fails if the destination appears
    concurrently, even when the other directory is empty.
    """
    programs = destination.parent
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"目标已有文件或安装，不会覆盖：{destination}")
    _check_entry(source, directory=True)
    _check_entry(source / EXE_NAME, directory=False)
    _check_entry(source / "_internal", directory=True)
    manifest = source / PACKAGE_META
    _check_entry(manifest, directory=False)
    try:
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
        if metadata["version"] != VERSION or metadata["runtime"]["onedir"] is not True:
            raise ValueError("unexpected package metadata")
    except (KeyError, TypeError, ValueError) as error:
        raise OSError("当前程序的发布包清单无效，请重新解压完整发布包。") from error

    _check_entry(programs.parent, directory=True)
    programs.mkdir(exist_ok=True)
    _check_entry(programs, directory=True)
    with tempfile.TemporaryDirectory(prefix=".EveTech-install-", dir=programs) as temp:
        staged = Path(temp) / "EveTech"
        staged.mkdir()
        for name in (EXE_NAME, PACKAGE_META):
            _copy_file(source / name, staged / name)
        for name in _BUNDLE_DIRS:
            original = source / name
            if name == "_internal" or original.exists() or original.is_symlink():
                _copy_directory(original, staged / name)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"目标已有文件或安装，不会覆盖：{destination}")
        staged.rename(destination)
    return destination / EXE_NAME


def installed_version(directory):
    """Version written by a previous EveTech install, or None when unreadable."""
    meta = Path(directory) / PACKAGE_META
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
        version = str(data.get("version") or "")
    except (OSError, ValueError, TypeError):
        return None
    return version or None


def replace_installation(source, destination):
    """Replace an existing install, keeping the old program as a sibling backup."""
    destination = Path(destination)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    previous = installed_version(destination) or "old"
    backup = destination.with_name(f"{destination.name}-backup-{previous}-{stamp}")
    if backup.exists():
        raise FileExistsError(str(backup))
    destination.rename(backup)
    try:
        executable = install_package(source, destination)
    except OSError:
        if destination.exists():
            shutil.rmtree(destination, ignore_errors=True)
        backup.rename(destination)
        raise
    return executable, backup


def start_installed(executable):
    # Launch through the ordinary Windows Shell so its normal launch checks
    # apply. PyInstaller starts a new instance for a different archive path.
    os.startfile(str(executable), "open", cwd=str(executable.parent))
