"""Launch supported Windows wallpaper hosts and export the bundled Aurora scene."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import urllib.request
from functools import lru_cache
from pathlib import Path

import psutil

try:
    import winreg
except ImportError:  # Non-Windows test hosts.
    winreg = None

LIVELY_SITE = "https://livelywallpaper.net/"
LIVELY_SETUP_URL = ("https://github.com/lively-community/lively/releases/download/"
                    "v2.2.1.0/lively_setup_x86_full_v2210.exe")
LIVELY_SETUP_SIZE = 218063717
LIVELY_SETUP_HASH = "98f4e96bb8e2c416384eeaf48016eadaea9dce8263b8d212052775ebcf2d7e34"
BING_SITE = "https://www.microsoft.com/zh-cn/download/details.aspx?id=101202"
WINDOWS_BACKGROUND = "ms-settings:personalization-background"
LIVELY_UNINSTALL_KEY = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{E3E43E1B-DEC8-44BF-84A6-243DBA3F2CB1}_is1"
)
FILES = ("index.html", "aurora.js", "emission.js", "stars.webp",
         "LivelyInfo.json", "LivelyProperties.json", "thumbnail.jpg", "README.md")


class WallpaperError(Exception):
    """An actionable wallpaper error."""


_DEPENDENCIES = {
    "lively": ("Lively Wallpaper", "rocksdanister.LivelyWallpaper", LIVELY_SITE),
    "bing": ("Bing 壁纸", "Microsoft.BingWallpaper", BING_SITE),
}


def dependency_name(key):
    return _DEPENDENCIES[key][0]


def dependency_site(key):
    return _DEPENDENCIES[key][2]


class WallpaperDependencyMissing(WallpaperError):
    def __init__(self, key):
        self.key = key
        self.name = _DEPENDENCIES[key][0]
        super().__init__(f"未找到 {self.name}。")


def install_lively(progress, cancelled):
    """Download the pinned official interactive installer after confirmation."""
    _windows_user_data()
    with tempfile.TemporaryDirectory(prefix="EveTech-Lively-") as directory:
        path = Path(directory) / "lively_setup_x86_full_v2210.exe"
        digest = hashlib.sha256()
        count = 0
        progress("download", 0, LIVELY_SETUP_SIZE)
        try:
            request = urllib.request.Request(LIVELY_SETUP_URL, headers={"User-Agent": "EveTech/1.9"})
            with urllib.request.urlopen(request, timeout=20) as response, path.open("wb") as out:
                while not cancelled.is_set():
                    block = response.read(512 * 1024)
                    if not block:
                        break
                    count += len(block)
                    if count > LIVELY_SETUP_SIZE:
                        raise WallpaperError("安装包大小异常，已停止下载。")
                    out.write(block)
                    digest.update(block)
                    progress("download", count, LIVELY_SETUP_SIZE)
        except OSError as error:
            raise WallpaperError("Lively 下载中断，请检查网络或磁盘空间后重试。") from error
        if cancelled.is_set():
            raise WallpaperError("已取消下载 Lively。")
        progress("verify", count, LIVELY_SETUP_SIZE)
        if count != LIVELY_SETUP_SIZE or digest.hexdigest() != LIVELY_SETUP_HASH:
            raise WallpaperError("Lively 安装包校验失败，未启动安装。")
        if cancelled.is_set():
            raise WallpaperError("已取消下载 Lively。")
        progress("install", count, LIVELY_SETUP_SIZE)
        try:
            result = subprocess.run([str(path)], cwd=directory, timeout=900)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise WallpaperError("无法完成安装，请检查 Lively 安装器窗口。") from error
        if result.returncode:
            raise WallpaperError("Lively 安装未完成或已被取消。")


def install_wallpaper_dependency(key):
    """Called only after the settings UI obtains consent for this package."""
    name, package_id, website = _DEPENDENCIES[key]
    local = _windows_user_data()
    winget = local / "Microsoft" / "WindowsApps" / "winget.exe"
    if not winget.is_file():
        raise WallpaperError(f"未找到 WinGet，请在官网下载 {name}：{website}")
    try:
        result = subprocess.run(
            [str(winget), "install", "--id", package_id, "--exact", "--source", "winget",
             "--interactive", "--accept-source-agreements"],
            cwd=winget.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=900, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise WallpaperError(f"等待 {name} 安装超时。若安装器仍开着，请完成或关闭它，再重试启用。") from error
    except OSError as error:
        raise WallpaperError(f"无法启动 WinGet，请在官网下载 {name}：{website}") from error
    if result.returncode:
        raise WallpaperError(f"{name} 未装好（WinGet 返回 {result.returncode}）。可重试或使用官方链接。")


@lru_cache(maxsize=1)
def wallpaper_assets():
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    return base / "wallpapers"


def aurora_source():
    source = wallpaper_assets() / "aurora-sky"
    if any(not (source / name).is_file() for name in FILES):
        raise WallpaperError("极光资源不完整。请重新解压 EveTech，或在源码仓库内运行。")
    return source


def export_aurora(destination):
    source = aurora_source()
    destination = Path(destination)
    with tempfile.TemporaryDirectory(prefix="evetech-wallpaper-", dir=destination.parent) as staging:
        archive = Path(staging) / "AuroraSky-Lively.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
            for name in FILES:
                package.write(source / name, name)
        archive.replace(destination)


def _windows_user_data():
    if sys.platform != "win32" or not os.environ.get("LOCALAPPDATA"):
        raise WallpaperError("桌面壁纸需在已登录的 Windows 会话中应用。")
    return Path(os.environ["LOCALAPPDATA"])


def lively_executable(local):
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, LIVELY_UNINSTALL_KEY, 0, winreg.KEY_READ | view) as key:
                    root = Path(winreg.QueryValueEx(key, "InstallLocation")[0])
            except (OSError, TypeError):
                continue
            exe = root / "Lively.exe"
            if exe.is_absolute() and exe.is_file():
                return exe
    parents = [local / "Programs"]
    parents.extend(Path(os.environ[key]) for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
                   if os.environ.get(key))
    return next((exe for root in parents if (exe := root / "Lively Wallpaper" / "Lively.exe").is_file()), None)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def lively_library(data):
    settings = _read_json(data / "Settings.json")
    configured = settings.get("WallpaperDir") if isinstance(settings, dict) else None
    library = Path(configured) if isinstance(configured, str) else None
    return (library if library and library.is_absolute() else data / "Library") / "wallpapers"


def install_aurora(library):
    source = aurora_source()
    # Each shipped revision has its own folder so Lively can keep a running
    # wallpaper and the user can keep library presets attached to it.
    digest = hashlib.sha256()
    for name in FILES:
        digest.update((source / name).read_bytes())
    library.mkdir(parents=True, exist_ok=True)
    destination = library / ("EveTech-AuroraSky-" + digest.hexdigest()[:12])
    if destination.is_dir():
        if all((destination / name).is_file() for name in FILES):
            return destination
        raise WallpaperError("Lively 壁纸库中的极光资源不完整。可使用导出的 ZIP 重新导入。")
    with tempfile.TemporaryDirectory(prefix="evetech-wallpaper-", dir=library.parent) as staging:
        copied = Path(staging) / "aurora"
        copied.mkdir()
        for name in FILES:
            shutil.copyfile(source / name, copied / name)
        try:
            copied.rename(destination)
        except FileExistsError:
            if not all((destination / name).is_file() for name in FILES):
                raise
    return destination


def _launch(exe, *arguments):
    subprocess.Popen([str(exe), *map(str, arguments)], cwd=exe.parent,
                     creationflags=subprocess.CREATE_NO_WINDOW)


def _lively_host():
    local = _windows_user_data()
    exe = lively_executable(local)
    if not exe:
        raise WallpaperDependencyMissing("lively")
    return exe, local / "Lively Wallpaper"


def apply_aurora():
    aurora_source()  # Do not offer to install a player if the scene itself is missing.
    exe, data = _lively_host()
    destination = install_aurora(lively_library(data))
    _launch(exe, "setwp", "--file", destination)
    for _ in range(24):
        layout = _read_json(data / "WallpaperLayout.json")
        if isinstance(layout, list):
            for record in layout:
                info_path = record.get("LivelyInfoPath") if isinstance(record, dict) else None
                if isinstance(info_path, str) and Path(info_path) == destination:
                    return "Lively 已选用极光天幕。"
        time.sleep(.5)
    return "已向 Lively 发送应用指令。若桌面没变化，可在 Lively 壁纸库选择极光天幕。"


def open_lively():
    exe, _data = _lively_host()
    _launch(exe, "app", "--showApp", "true")
    return "已请求打开 Lively。可在其中暂停极光或切换壁纸。"


def launch_bing():
    local = _windows_user_data()
    if any((p.info.get("name") or "").casefold() == "bingwallpaperapp.exe"
           for p in psutil.process_iter(["name"])):
        return "Bing 壁纸已在运行。"
    exe = local / "Microsoft" / "BingWallpaperApp" / "BingWallpaperApp.exe"
    if exe.is_file():
        _launch(exe)
        return "已启动 Bing 壁纸。每日图片由微软应用更新。"

    # Resolve the actual Start-menu app ID for the Microsoft Store edition.
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "Get-StartApps | Where-Object { $_.AppID -like 'Microsoft.BingWallpaper_8wekyb3d8bbwe!*' } | "
             "Select-Object -First 1 -ExpandProperty AppID"],
            capture_output=True, text=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as error:
        raise WallpaperError("查找微软商店版 Bing 壁纸超时。可稍后重试，或从开始菜单启动。") from error
    if result.returncode:
        raise WallpaperError("无法检查微软商店版 Bing 壁纸。请稍后重试，或从开始菜单启动。")
    app_id = result.stdout.strip()
    if re.fullmatch(r"Microsoft\.BingWallpaper_8wekyb3d8bbwe![A-Za-z0-9._-]+", app_id, re.IGNORECASE):
        os.startfile("shell:AppsFolder\\" + app_id)
        return "已请求启动微软商店版 Bing 壁纸。"
    raise WallpaperDependencyMissing("bing")


def _process_running(name):
    target = name.casefold()
    try:
        return any((process.info.get("name") or "").casefold() == target
                   for process in psutil.process_iter(["name"]))
    except (psutil.Error, OSError):
        return False


def bing_executable(local=None):
    """Official desktop Bing Wallpaper app; the Store edition is started by AppID."""
    local = local or _windows_user_data()
    exe = local / "Microsoft" / "BingWallpaperApp" / "BingWallpaperApp.exe"
    return exe if exe.is_file() else None


def bing_thumbnail():
    """Return the latest local Bing background, if the official app caches one."""
    try:
        local = _windows_user_data()
    except WallpaperError:
        return None
    roots = (local / "Microsoft" / "BingWallpaperApp" / "WPImages",
             local / "Microsoft" / "BingWallpaper" / "WPImages")
    candidates = []
    for root in roots:
        if not root.is_dir():
            continue
        try:
            candidates.extend(path for path in root.iterdir()
                              if path.is_file() and path.suffix.casefold() in {".jpg", ".jpeg", ".png", ".webp"})
        except OSError:
            continue
    try:
        return max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None
    except OSError:
        return None


def dependency_state(key):
    """What the manager UI needs: installed, running and where it lives."""
    if key == "lively":
        try:
            exe = lively_executable(_windows_user_data())
        except WallpaperError:
            return {"key": key, "name": dependency_name(key), "installed": False,
                    "running": False, "path": None}
        return {"key": key, "name": dependency_name(key), "installed": bool(exe),
                "running": _process_running("Lively.exe"), "path": exe}
    exe = None
    try:
        exe = bing_executable()
    except WallpaperError:
        pass
    installed = bool(exe) or _bing_store_installed()
    return {"key": key, "name": dependency_name(key), "installed": installed,
            "running": _process_running("BingWallpaperApp.exe"), "path": exe}


BING_PACKAGE_KEY = (
    r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
    r"\AppModel\Repository\Packages"
)
BING_PACKAGE_PREFIX = "Microsoft.BingWallpaper_"


def _bing_registry_installed():
    """Fast path: the current user's AppX repository lists installed packages.

    Return True/False when at least one package repository was readable, or
    None when no repository could be inspected (so the caller falls back to
    PowerShell).
    """
    if winreg is None:
        return None
    checked = False
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, BING_PACKAGE_KEY, 0, winreg.KEY_READ | view) as key:
                    checked = True
                    index = 0
                    while True:
                        try:
                            name = winreg.EnumKey(key, index)
                        except OSError:
                            break
                        if name.startswith(BING_PACKAGE_PREFIX):
                            return True
                        index += 1
            except OSError:
                continue
    return False if checked else None


def _bing_store_installed():
    if sys.platform != "win32":
        return False
    registry = _bing_registry_installed()
    if registry is not None:
        return registry
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "Get-AppxPackage -Name Microsoft.BingWallpaper | Select-Object -First 1 -ExpandProperty Name"],
            capture_output=True, text=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return result.returncode == 0 and result.stdout.strip() == "Microsoft.BingWallpaper"


def uninstall_wallpaper_dependency(key):
    """Remove a wallpaper host only after the UI obtains consent."""
    name, package_id, website = _DEPENDENCIES[key]
    local = _windows_user_data()
    winget = local / "Microsoft" / "WindowsApps" / "winget.exe"
    if not winget.is_file():
        raise WallpaperError(f"未找到 WinGet，请在「设置 → 应用」中卸载 {name}，或访问：{website}")
    try:
        result = subprocess.run(
            [str(winget), "uninstall", "--id", package_id, "--exact", "--source", "winget",
             "--accept-source-agreements"],
            cwd=winget.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=600, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise WallpaperError(f"等待 {name} 卸载超时。可在「设置 → 应用」中继续卸载。") from error
    except OSError as error:
        raise WallpaperError(f"无法启动 WinGet，请在「设置 → 应用」中卸载 {name}。") from error
    if result.returncode:
        raise WallpaperError(f"{name} 未卸载（WinGet 返回 {result.returncode}）。"
                             "商店版可在「设置 → 应用 → 已安装的应用」中卸载。")
    return f"已请求卸载 {name}。若仍能看到它，可在「设置 → 应用」中确认。"


def lively_wallpapers():
    """Wallpapers already inside the user's Lively library, for the manager list."""
    try:
        _exe, data = _lively_host()
    except (WallpaperDependencyMissing, WallpaperError):
        return []
    library = lively_library(data)
    if not library.is_dir():
        return []
    found = []
    for entry in sorted(library.iterdir(), key=lambda item: item.name.casefold()):
        if not entry.is_dir():
            continue
        info = _read_json(entry / "LivelyInfo.json")
        if not isinstance(info, dict):
            continue
        title = str(info.get("Title") or "").strip() or entry.name
        kind = str(info.get("Type") or "").strip()
        found.append({"name": title, "path": entry, "type": kind})
    return found


def apply_lively_wallpaper(path):
    exe, _data = _lively_host()
    path = Path(path)
    if not (path / "LivelyInfo.json").is_file():
        raise WallpaperError("这个文件夹不是 Lively 壁纸。请选择含 LivelyInfo.json 的文件夹。")
    _launch(exe, "setwp", "--file", path)
    return f"已向 Lively 发送应用指令：{path.name}。若桌面没变化，可在 Lively 壁纸库中选择。"


def set_lively_playback(playing):
    exe, _data = _lively_host()
    _launch(exe, "app", "--play", "true" if playing else "false")
    return "已恢复动态壁纸。" if playing else "已暂停动态壁纸。"


def quit_bing():
    if not _process_running("BingWallpaperApp.exe"):
        return "Bing 壁纸没有在运行。"
    closed = False
    for process in psutil.process_iter(["name"]):
        if (process.info.get("name") or "").casefold() == "bingwallpaperapp.exe":
            try:
                process.terminate()
                closed = True
            except (psutil.Error, OSError):
                continue
    return "已请求退出 Bing 壁纸。" if closed else "无法退出 Bing 壁纸，可在任务栏托盘图标上右键退出。"

