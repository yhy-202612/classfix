"""ESO videos, official Lively previews and two pinned Lively projects."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request
from zipfile import ZipFile

from . import wallpaper
from .storage import data_directory

CDN = "https://cdn.eso.org/videos/"
GALLERY = "https://livelywallpaper.net/wallpapers/"


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent": "EveTech/1.9"})


@dataclass(frozen=True)
class Project:
    key: str
    name: str
    credit: str = "Lively 官网"
    repo: str = ""
    release: str = ""
    size: int = 0
    sha256: str = ""

    @property
    def cover(self):
        return self.path(True).with_suffix(".jpg")

    @property
    def details(self):
        return f"Lively ZIP  ·  {self.size / 1048576:.1f} MB" if self.repo else "Lively 商店版目录"

    def url(self, preview):
        if self.repo:
            if preview:
                return f"https://raw.githubusercontent.com/rocksdanister/{self.repo}/preview.gif"
            return f"https://github.com/rocksdanister/{self.release}"
        if not preview:
            raise ValueError("Use the official Lively app")
        return f"https://cdn.livelywallpaper.net/previews/{self.key}.gif"

    def path(self, preview=False):
        root = data_directory() / "wallpapers" / "lively"
        return root / "previews" / (self.key + ".gif") if preview else root / (self.key + ".zip")

    def downloaded(self):
        try:
            return bool(self.repo) and self.path().stat().st_size == self.size
        except OSError:
            return False


PROJECTS = (
    Project("rain", "Rain · 雨窗", "rocksdanister · CC BY-NC-SA 3.0", "rain/threejs",
            "rain/releases/download/v3/Rain_v3.zip", 18557264,
            "48bdd9da1bbfecdcffe6479c1d44e6175bddc4e4bf847fdf053ba61cefb06186"),
    Project("fluids", "Fluids · 流体", "PavelDoGreat · MIT", "WebGL-Fluid-Simulation/lively",
            "WebGL-Fluid-Simulation/releases/download/v6/Fluids_v6.zip", 1347173,
            "aecabf3d46fcec1233ffc53a9f70058c2b165545587708bd5c2a3c051d785414"),
)


def official_catalog():
    with urllib.request.build_opener(_NoRedirect()).open(_request(GALLERY), timeout=12) as response:
        page = response.read(1024 * 1024).decode("utf-8", "replace")
    keys = re.findall(r'href="/wallpapers/([a-z0-9-]{1,60})/"', page)
    if not keys:
        raise ValueError("Missing catalog")
    return [Project(k, k.replace("-", " ").title()) for k in dict.fromkeys(keys)][:240]


def artwork(project, cover, cancel, progress):
    dest = project.cover if cover else project.path(True)
    if dest.is_file():
        return dest
    url = project.url(True)
    if cover:
        url = url.replace("/preview.gif", "/thumbnail.jpg").replace("/previews/", "/thumbs/").replace(".gif", ".jpg")
    cap = 2_000_000 if cover else 15_000_000
    dest.parent.mkdir(exist_ok=True, parents=True)
    with urllib.request.build_opener(_NoRedirect()).open(_request(url), timeout=12) as resp:
        total = int(resp.headers.get("Content-Length", "0"))
        data = bytearray()
        while not cancel.is_set():
            block = resp.read(65536)
            if not block:
                break
            data.extend(block)
            if len(data) > cap:
                raise ValueError("Oversize artwork")
            progress(len(data), total)
    if cancel.is_set():
        return None
    if (total and total != len(data)) or not data.startswith(b"\xff\xd8" if cover else b"GIF8"):
        raise ValueError("Invalid artwork")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        part = Path(temp) / "image"
        part.write_bytes(data)
        os.replace(part, dest)
    return dest


@dataclass(frozen=True)
class Scene:
    key: str
    name: str
    credit: str
    height: int
    seconds: int
    size: int
    sha256: str
    preview_size: int
    preview_sha256: str

    @property
    def cover(self):
        return wallpaper.aurora_source().parent / "eso" / (self.key + ".jpg")

    @property
    def details(self):
        return f"{self.height}p  ·  {self.seconds} 秒  ·  {self.size / 1048576:.1f} MB"

    def url(self, preview):
        if preview:
            extension = "mp4" if self.key == "eso1707c" else "m4v"
            return f"{CDN}medium_podcast/{self.key}.{extension}"
        if self.height == 1080:
            return f"{CDN}hd_1080p25_screen/{self.key}.mp4"
        return f"{CDN}hd_and_apple/{self.key}.m4v"

    def path(self, preview=False):
        root = data_directory() / "wallpapers" / "eso"
        return (root / "previews" if preview else root) / (self.key + ".mp4")

    def downloaded(self):
        try:
            return self.path().stat().st_size == self.size
        except OSError:
            return False


def catalog():
    source = wallpaper.aurora_source().parent / "eso" / "catalog.json"
    try:
        items = [Scene(**entry) for entry in json.loads(source.read_text(encoding="utf-8"))]
        if all(re.fullmatch(r"[a-zA-Z0-9_-]+", item.key) and item.height in (720, 1080)
               and 0 < item.size <= 160_000_000 and 0 < item.preview_size <= 12_000_000
               for item in items):
            return items
    except (OSError, TypeError, ValueError):
        pass
    return []


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def obtain(scene, preview, cancel, progress):
    """Validate cached bytes too. Publish a file only after the final hash matches."""
    if isinstance(scene, Project):
        if preview:
            return artwork(scene, False, cancel, progress)
        if scene not in PROJECTS:
            raise ValueError("Unknown project")
    preview = preview and not scene.downloaded()
    destination = scene.path(preview)
    size = scene.preview_size if preview else scene.size
    digest = scene.preview_sha256 if preview else scene.sha256
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size == size:
        with destination.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == digest:
                return destination
    if cancel.is_set():
        return None
    request = _request(scene.url(preview))
    opener = urllib.request.build_opener() if scene in PROJECTS else urllib.request.build_opener(_NoRedirect())
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".partial-") as temp:
        part = Path(temp) / "clip"
        hashed = hashlib.sha256()
        count = last = 0
        with opener.open(request, timeout=15) as response, part.open("wb") as target:
            if response.status != 200:
                raise ValueError("Unexpected response")
            while not cancel.is_set():
                block = response.read(128 * 1024)
                if not block:
                    break
                count += len(block)
                if count > size:
                    raise ValueError("Oversize video")
                hashed.update(block)
                target.write(block)
                percent = count * 100 // size
                if percent > last:
                    progress(count, size)
                    last = percent
        if cancel.is_set():
            return None
        if count != size or hashed.hexdigest() != digest:
            raise ValueError("Incomplete or changed video")
        os.replace(part, destination)
    return destination


def apply(scene):
    if not scene.downloaded():
        raise wallpaper.WallpaperError("壁纸文件不可用，请重新下载。")
    exe, data = wallpaper._lively_host()
    if isinstance(scene, Project):
        if scene not in PROJECTS:
            raise wallpaper.WallpaperError("请在商店版 Lively 中设置这款壁纸。")
        library = wallpaper.lively_library(data)
        library.mkdir(exist_ok=True, parents=True)
        folder = library / ("EveTech-Project-" + scene.key + "-" + scene.sha256[:10])
        if not folder.exists():
            with scene.path().open("rb") as handle, tempfile.TemporaryDirectory(dir=library.parent) as temp:
                if hashlib.file_digest(handle, "sha256").hexdigest() != scene.sha256:
                    raise wallpaper.WallpaperError("壁纸包校验失败。")
                # Only the exact upstream ZIPs pinned above can reach extraction.
                with ZipFile(handle) as archive:
                    archive.extractall(Path(temp) / "project")
                (Path(temp) / "project").rename(folder)
        return wallpaper.apply_lively_wallpaper(folder)
    wallpaper._launch(exe, "setwp", "--file", scene.path())
    return f"已请求 Lively 应用「{scene.name}」。"
