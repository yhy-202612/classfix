"""Prepare one local video for preview, without modifying its presentation."""

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from .pptx import MAX_EXTRACT, VIDEO_EXTENSIONS, external_path


class PreviewError(Exception):
    """The selected video cannot be opened as local media."""


@dataclass
class PreviewFile:
    path: Path
    temporary: tempfile.TemporaryDirectory | None = None

    def close(self):
        if self.temporary is not None:
            self.temporary.cleanup()


def prepare_video(deck, media):
    """Extract or resolve local media for the in-window preview (temporary file)."""
    if media.availability != "present" or media.location not in {"embedded", "linked"}:
        raise PreviewError("此视频不是可读取的本地文件。")
    if media.location == "linked":
        try:
            path = external_path(deck, media.target)
            if path is None or not path.is_file():
                raise PreviewError("本地链接已失效，请重新检索课件。")
        except (OSError, ValueError) as error:
            raise PreviewError("无法读取本地视频链接。") from error
        if path.suffix.casefold() not in VIDEO_EXTENSIONS:
            raise PreviewError("此链接没有受支持的视频扩展名，EveTech 不会打开它。")
        return PreviewFile(path)

    suffix = Path(media.target).suffix.casefold()
    if suffix not in VIDEO_EXTENSIONS:
        raise PreviewError("此嵌入媒体没有受支持的视频扩展名。")
    temporary = None
    try:
        with ZipFile(deck) as archive:
            info = archive.getinfo(media.target)
            if info.is_dir() or not info.file_size:
                raise PreviewError("课件里的视频为空或已损坏。")
            if info.file_size > MAX_EXTRACT:
                raise PreviewError("内嵌视频大于 512 MiB，请从 PowerPoint 导出后播放。")
            # A Windows decoder may briefly keep a handle after playback stops.
            # Cleanup must not prevent the dialog from closing in that case.
            temporary = tempfile.TemporaryDirectory(prefix="evetech-preview-", ignore_cleanup_errors=True)
            # Never use the archive member's path as an extraction destination.
            path = Path(temporary.name) / ("video" + suffix)
            with archive.open(info) as reader, path.open("xb") as writer:
                shutil.copyfileobj(reader, writer, 256 * 1024)
        return PreviewFile(path, temporary)
    except (OSError, BadZipFile, KeyError, RuntimeError, ValueError, NotImplementedError) as error:
        if temporary is not None:
            temporary.cleanup()
        raise PreviewError("无法提取内嵌视频。课件可能已更改、损坏，或临时目录不可写。") from error


def prepare_player_file(deck, media):
    """Resolve media for the separate player process.

    Embedded media is extracted to a named file in the system temporary folder
    so the child process can open it after this one moves on; linked media is
    used in place. The caller only plays files that already passed the checks.
    """
    if media.location == "linked":
        path = external_path(deck, media.target)
        if path is None or not path.is_file():
            raise PreviewError("本地链接已失效，请重新检索课件。")
        if path.suffix.casefold() not in VIDEO_EXTENSIONS:
            raise PreviewError("此链接没有受支持的视频扩展名，EveTech 不会打开它。")
        return path
    if media.location != "embedded" or media.availability != "present":
        raise PreviewError("此视频不是可读取的本地文件。")
    suffix = Path(media.target).suffix.casefold()
    if suffix not in VIDEO_EXTENSIONS:
        raise PreviewError("此嵌入媒体没有受支持的视频扩展名。")
    try:
        with ZipFile(deck) as archive:
            info = archive.getinfo(media.target)
            if info.is_dir() or not info.file_size:
                raise PreviewError("课件里的视频为空或已损坏。")
            if info.file_size > MAX_EXTRACT:
                raise PreviewError("内嵌视频大于 512 MiB，请从 PowerPoint 导出后播放。")
            target = Path(tempfile.gettempdir()) / f"EveTech-play-{uuid4().hex}{suffix}"
            with archive.open(info) as reader, target.open("xb") as writer:
                shutil.copyfileobj(reader, writer, 256 * 1024)
            return target
    except (OSError, BadZipFile, KeyError, RuntimeError, ValueError, NotImplementedError) as error:
        raise PreviewError("无法提取内嵌视频。课件可能已更改、损坏，或临时目录不可写。") from error

