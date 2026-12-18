"""Build a portable folder containing a deck and its local linked videos."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .find import rewrite_copy_links
from .pptx import OPEN_XML_PRESENTATIONS, external_path, read_deck


class PackageError(RuntimeError):
    pass


@dataclass
class PackageResult:
    directory: Path
    deck: Path
    files: list[str] = field(default_factory=list)
    packaged_media: list[dict] = field(default_factory=list)
    unresolved: list[dict] = field(default_factory=list)


def _safe_name(name):
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(". ")
    return (cleaned or "课件")[:80]


def _unique_directory(parent, base):
    candidate = parent / base
    if not candidate.exists():
        return candidate
    for index in range(2, 10000):
        candidate = parent / f"{base} ({index})"
        if not candidate.exists():
            return candidate
    raise PackageError("目标位置已有同名搬运包，无法创建新文件夹。")


def _unique_media_name(directory, name):
    candidate = directory / name
    if not candidate.exists():
        return name
    path = Path(name)
    for index in range(2, 10000):
        candidate_name = f"{path.stem} ({index}){path.suffix}"
        if not (directory / candidate_name).exists():
            return candidate_name
    raise PackageError("视频重名过多，无法生成搬运包。")


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_manifest(directory, deck_name, packaged_media, unresolved, incomplete):
    payload = {
        "format": 1,
        "created": datetime.now().isoformat(timespec="seconds"),
        "deck": deck_name,
        "media": packaged_media,
        "unresolved": unresolved,
        "incomplete_slides": incomplete,
    }
    (directory / "manifest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                            encoding="utf-8")


def _write_readme(directory, deck_name, packaged_media, unresolved):
    lines = [
        "课件搬运包",
        f"课件：{deck_name}",
        f"已打包外链视频：{len(packaged_media)} 个",
        f"未处理引用：{len(unresolved)} 条",
        "",
        "使用说明：",
        "1. 请把整个文件夹一起复制到教室电脑，不要只复制 PPT。",
        "2. 打开文件夹里的 PPT；其中已打包视频的链接已改为相对路径。",
        "3. 原课件不会被修改，本包是独立副本。",
        "4. 首版只收集课件和本机找到的外链视频；音频、字体和其他附件不在包内。",
    ]
    if unresolved:
        lines.append("")
        lines.append("未处理引用：")
        for item in unresolved:
            lines.append(f"  - 第 {item.get('slide', '?')} 页 {item.get('name', '未知')}：{item.get('reason', '未找到')}")
    lines.append("")
    lines.append("manifest.json 记录了打包明细和校验值。")
    (directory / "使用说明.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def create_transport_package(deck_path, parent_directory):
    """Copy a deck and its local linked videos into a new portable folder.

    The original deck is never modified.  Linked video targets in the copied
    deck are rewritten to paths relative to the package root.
    """
    deck_path = Path(deck_path)
    if not deck_path.is_file():
        raise PackageError("找不到课件文件。")
    if deck_path.suffix.lower() not in OPEN_XML_PRESENTATIONS:
        raise PackageError("请选择 PPTX、PPTM、PPSX 或 PPSM 课件。")
    if (deck_path.parent / f"~${deck_path.name}").exists():
        raise PackageError("课件正在 PowerPoint 中打开。请先保存并关闭，再重新打包。")
    source_deck = read_deck(deck_path)
    if source_deck.check.status == "problem":
        raise PackageError("无法读取课件结构。请先在 PowerPoint 中试开，或另存为 PPTX 后重试。")
    parent = Path(parent_directory).expanduser()
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise PackageError("无法访问保存位置，请选择一个可写的文件夹。") from error
    try:
        temporary = Path(tempfile.mkdtemp(prefix=".evetech-pack-", dir=parent))
    except OSError as error:
        raise PackageError("无法在所选位置创建搬运包临时目录，请检查权限和磁盘空间。") from error
    try:
        packaged_deck = temporary / deck_path.name
        try:
            shutil.copy2(deck_path, packaged_deck)
        except OSError as error:
            raise PackageError("无法复制课件，请检查课件是否被占用或磁盘空间是否足够。") from error
        packaged_media = []
        unresolved = []
        copied = {}
        rewrites = {}
        media_dir = temporary / "media"
        for media in source_deck.media:
            base = {"slide": media.slide, "name": media.name,
                    "location": media.location, "target": media.target}
            if media.location == "embedded":
                if media.availability != "present":
                    unresolved.append({**base, "reason": "课件内视频已丢失，无法从原文件导出。"})
                continue
            if media.location != "linked" or media.availability != "present":
                unresolved.append({**base, "reason": media.state_text})
                continue
            source = external_path(deck_path, media.target)
            if source is None or not source.is_file():
                unresolved.append({**base, "reason": "路径无法读取，或目标不是本机文件。"})
                continue
            key = source.resolve()
            existing = copied.get(key)
            if existing is None:
                destination = None
                try:
                    media_dir.mkdir(exist_ok=True)
                    name = _unique_media_name(media_dir, source.name)
                    destination = media_dir / name
                    shutil.copy2(source, destination)
                    source_digest = _sha256(source)
                    if _sha256(destination) != source_digest:
                        raise OSError("copy verification failed")
                except OSError:
                    if destination is not None:
                        destination.unlink(missing_ok=True)
                    unresolved.append({**base, "reason": "复制失败，请检查磁盘空间和文件权限。"})
                    continue
                copied[key] = (destination, source_digest)
                packaged_media.append({
                    "slide": media.slide,
                    "name": source.name,
                    "packaged_as": f"media/{destination.name}",
                    "sha256": source_digest,
                })
            else:
                destination, source_digest = existing
                packaged_media.append({
                    "slide": media.slide,
                    "name": destination.name,
                    "packaged_as": f"media/{destination.name}",
                    "sha256": source_digest,
                })
            new_target = os.path.relpath(destination, temporary)
            rewrites.setdefault(media.rels_part, {})[media.target] = new_target
        if rewrites:
            try:
                rewrite_copy_links(packaged_deck, rewrites)
            except (OSError, ValueError, KeyError) as error:
                raise PackageError("无法改写课件副本中的视频链接，课件未生成。") from error
        verified = read_deck(packaged_deck)
        if verified.check.status == "problem":
            raise PackageError("改写后课件无法读取，搬运包未生成。")
        for item in packaged_media:
            expected = Path(item["packaged_as"]).name
            if not any(media.location == "linked" and media.availability == "present"
                       and Path(media.target.replace("\\", "/")).name == expected
                       for media in verified.media):
                raise PackageError("改写后仍有视频无法读取，搬运包未生成。")
        _write_manifest(temporary, deck_path.name, packaged_media, unresolved, source_deck.incomplete)
        _write_readme(temporary, deck_path.name, packaged_media, unresolved)
        files = sorted(path.relative_to(temporary).as_posix()
                       for path in temporary.rglob("*") if path.is_file())
        final = _unique_directory(parent, f"{_safe_name(deck_path.stem)} 搬运包")
        os.rename(temporary, final)
        return PackageResult(final, final / deck_path.name, files, packaged_media, unresolved)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
