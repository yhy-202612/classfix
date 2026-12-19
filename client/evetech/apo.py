"""Windows playback endpoints and reversible edits of Equalizer APO config.txt."""

import codecs
from dataclasses import dataclass
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .audio import read_audio
from .equalizer import GUID, Profile


@dataclass(frozen=True)
class Output:
    guid: str
    name: str
    default: bool = False


def outputs():
    state = read_audio()
    result = []
    for endpoint in state.endpoints or ([state.default] if state.default else []):
        guid = endpoint.id.rsplit(".", 1)[-1].lower()
        if endpoint.state == "可用" and GUID.fullmatch(guid):
            default = bool(state.default and endpoint.id == state.default.id)
            result.append(Output(guid, endpoint.name, default))
    return sorted(result, key=lambda item: not item.default)


def config_file():
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\EqualizerAPO") as key:
            folder = Path(winreg.QueryValueEx(key, "ConfigPath")[0])
    except OSError:
        folder = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "EqualizerAPO" / "config"
    path = folder / "config.txt"
    return path if folder.is_absolute() and path.is_file() else None


# Read-only checks, using the effect IDs from Equalizer APO's RegistryHelper.h.
_APOS = {"{eacd2258-fcac-4ff4-b36d-419e924a6d79}", "{ec1cc9ce-faed-4822-828a-82a81a6f018f}"}


def device_status(guid):
    """Registration evidence only. A driver may still bypass the APO at runtime."""
    if sys.platform != "win32" or not GUID.fullmatch(guid):
        return "unknown"
    import winreg
    path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render\{guid}\FxProperties"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            values = {}
            for i in range(winreg.QueryInfoKey(key)[1]):
                name, value, _ = winreg.EnumValue(key, i)
                values[name.lower()] = value
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unknown"
    if values.get("{1da5d803-d492-4edd-8c23-e0c0ffee7f0e},5"):
        return "disabled"
    for n in (1, 2, 5, 6, 7, 13, 14, 15):
        data = values.get(f"{{d04e05a6-594b-4fb6-a80d-01af5eed7d1d}},{n}", [])
        if any(str(item).lower() in _APOS for item in (data if isinstance(data, list) else [data])):
            return "registered"
    return "missing"


_BEGIN = b"# EveTech EQ BEGIN "
_PAUSED = b"# EveTech EQ PAUSED\r\n"
_END = b"# EveTech EQ END"
_LIMIT = 2 * 1024 * 1024


def _section(guid, profile, paused):
    header = _BEGIN + guid.encode("ascii") + b" " + profile.dumps().encode("ascii")
    filters = b"" if paused else profile.filters(guid).encode("ascii")
    return header + b"\r\n" + filters + _END + b"\r\n"


def _parse(raw):
    # Only edit canonical generated sections, placed before any pre-existing
    # Device / Channel / Stage selection. Never decode or reformat the user's text.
    if b"\0" in raw:
        raise ValueError("不支持该 APO 文件编码，请先在配置编辑器中另存为 UTF-8。")
    body = raw.removeprefix(codecs.BOM_UTF8)
    paused = body.startswith(_PAUSED)
    body = body.removeprefix(_PAUSED)
    profiles = {}
    try:
        while body.startswith(_BEGIN):
            guid, data = body[len(_BEGIN):].split(b"\n", 1)[0].decode("ascii").split(" ", 1)
            profile = Profile.loads(data)
            section = _section(guid, profile, paused)
            if guid in profiles or not body.startswith(section):
                raise ValueError
            profiles[guid] = profile
            body = body[len(section):]
        if _BEGIN in body or _END in body or _PAUSED in body or (paused and not profiles):
            raise ValueError
    except ValueError as exc:
        raise ValueError("EveTech 配置段已被外部修改。已停止写入，请在 APO 配置编辑器中检查。") from exc
    return profiles, body, paused


def _read(path):
    if path.is_symlink() or path.stat().st_nlink != 1:
        raise ValueError("请使用常规配置文件，不能是链接。")
    with path.open("rb") as file:
        data = file.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError("APO 配置过大，请用配置编辑器手动管理。")
    return data


@dataclass(frozen=True)
class Config:
    path: Path
    raw: bytes
    profiles: dict
    original: bytes
    paused: bool = False

    @classmethod
    def open(cls, path):
        raw = _read(path)
        return cls(path, raw, *_parse(raw))

    def update(self, guid, profile):
        """Return a fresh snapshot. None removes only the selected output's EQ."""
        if not GUID.fullmatch(guid):
            raise ValueError("输出设备标识无效。")
        profiles = self.profiles.copy()
        if profile is None:
            profiles.pop(guid, None)
        else:
            profiles[guid] = profile
        return self._commit(profiles, self.paused and bool(profiles))

    def set_enabled(self, enabled):
        """Bypass all EveTech outputs together, retaining settings as comments."""
        if not self.profiles:
            raise ValueError("请先应用一份音效配置。")
        return self._commit(self.profiles, not enabled)

    def _commit(self, profiles, paused):
        bom = codecs.BOM_UTF8 if self.raw.startswith(codecs.BOM_UTF8) else b""
        sections = b"".join(_section(k, p, paused) for k, p in profiles.items())
        data = bom + (_PAUSED if paused else b"") + sections + self.original
        if len(data) > _LIMIT:
            raise ValueError("写入后配置过大，已取消。")
        if _read(self.path) != self.raw:
            raise ValueError("配置已在别处更改，请刷新后重试。")
        if data == self.raw:
            return self
        if not self.profiles:
            backup = self.path.with_suffix(".evetech.bak")
            try:
                with backup.open("xb") as file:
                    file.write(self.raw)
            except FileExistsError:
                # Keep the very first backup intact, even after a previous unlink.
                if backup.is_symlink() or not backup.is_file():
                    raise ValueError("无法创建安全的原始配置备份。")
        temp = None
        try:
            with NamedTemporaryFile(dir=self.path.parent, prefix="evetech-", delete=False) as file:
                temp = Path(file.name)
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            if _read(self.path) != self.raw:
                raise ValueError("配置已在别处更改，请刷新后重试。")
            os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return Config(self.path, data, profiles, self.original, paused)
