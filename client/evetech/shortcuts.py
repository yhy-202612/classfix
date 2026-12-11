"""Per-user Start menu and desktop shortcuts for the installed application.

Copying an executable does not register it with Windows: the Start menu and
Windows Search only find programs that have a shortcut under the user's Start
menu (or an App Paths registration). Creating the shortcuts here is what makes
the installed copy discoverable.
"""

import base64
import ctypes
import os
import subprocess
import sys
import uuid
from pathlib import Path

DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"
START_MENU = "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}"
LINK_NAME = "EveTech.lnk"


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


def _known_folder(identifier, fallback):
    """Resolve a Windows known folder so OneDrive-redirected Desktop still works."""
    if sys.platform != "win32":
        return fallback
    try:
        guid = _GUID.from_buffer_copy(uuid.UUID(identifier).bytes_le)
        path = ctypes.c_wchar_p()
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        ole32 = ctypes.WinDLL("ole32", use_last_error=True)
        shell32.SHGetKnownFolderPath.argtypes = (
            ctypes.POINTER(_GUID), ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) != 0:
            return fallback
        try:
            return Path(path.value)
        finally:
            ole32.CoTaskMemFree(path)
    except (OSError, AttributeError, ValueError):
        return fallback


def desktop_directory():
    return _known_folder(DESKTOP, Path.home() / "Desktop")


def start_menu_directory():
    appdata = os.environ.get("APPDATA")
    fallback = Path(appdata) / "Microsoft/Windows/Start Menu/Programs" if appdata else Path.home() / "Start Menu"
    return _known_folder(START_MENU, fallback)


def create_shortcut(link, target):
    """Create or replace one Windows shortcut; returns True when the file exists."""
    link, target = Path(link), Path(target)
    try:
        link.parent.mkdir(parents=True, exist_ok=True)

        def quoted(value):
            return str(value).replace("'", "''")

        # Keep WScript.Shell in its own process: the application process hosts
        # PowerPoint and Core Audio COM objects on a different apartment model.
        script = "\n".join((
            "$shell = New-Object -ComObject WScript.Shell",
            f"$link = $shell.CreateShortcut('{quoted(link)}')",
            f"$link.TargetPath = '{quoted(target)}'",
            f"$link.WorkingDirectory = '{quoted(target.parent)}'",
            f"$link.IconLocation = '{quoted(target)},0'",
            "$link.Description = 'EveTech 课堂故障诊断与急救助手'",
            "$link.Save()",
        ))
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        completed = subprocess.run(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
             "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
            check=False, capture_output=True, creationflags=0x08000000, timeout=45)
        return completed.returncode == 0 and link.is_file()
    except (OSError, subprocess.SubprocessError):
        return False


def install_shortcuts(executable):
    """Create the desktop and Start menu shortcuts for an installed program."""
    executable = Path(executable)
    if sys.platform != "win32" or not executable.is_file():
        return {}
    results = {}
    for name, directory in (("desktop", desktop_directory()), ("start_menu", start_menu_directory())):
        try:
            results[name] = create_shortcut(Path(directory) / LINK_NAME, executable)
        except OSError:
            results[name] = False
    return results
