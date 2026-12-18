"""Local courseware repair history and safe restore/batch relink operations."""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from .find import repair_all
from .pptx import OPEN_XML_PRESENTATIONS, VIDEO_EXTENSIONS, read_deck


class RepairError(RuntimeError):
    pass


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def record_repair(store, deck, backup, media, found, target):
    if store is None:
        return None
    deck = Path(deck).resolve()
    backup = Path(backup).resolve()
    found = Path(found).resolve()
    return store.record_repair(
        deck=str(deck),
        backup=str(backup),
        slide=media.slide,
        old_target=media.target,
        new_target=str(target),
        source=str(found),
        backup_sha256=sha256_file(backup),
        deck_sha256=sha256_file(deck),
    )


def repair_one(store, deck, media, found):
    """Repair one link and record the result without hiding a history failure."""
    backup, target = repair_all(Path(deck), [media], found)
    recorded = store is not None
    if recorded:
        try:
            record_repair(store, deck, backup, media, found, target)
        except Exception:
            recorded = False
    return backup, target, recorded


def restore_repair(store, entry):
    """Restore the backed-up deck only if the repaired deck is unchanged."""
    if entry.get("restored"):
        raise RepairError("这条修复记录已经恢复过。")
    deck = Path(entry["deck"])
    backup = Path(entry["backup"])
    if backup.resolve() == deck.resolve():
        raise RepairError("备份文件不能和课件是同一个文件。")
    if not backup.is_file():
        raise RepairError("备份文件不存在，无法恢复。")
    expected_backup = entry.get("backup_sha256") or ""
    if expected_backup and sha256_file(backup) != expected_backup:
        raise RepairError("备份文件内容已变化，无法确认它是原始课件，已停止恢复。")
    if not deck.is_file():
        raise RepairError("当前课件文件不存在，无法自动恢复；可手动从备份复制。")
    if (deck.parent / f"~${deck.name}").exists():
        raise RepairError("课件正在 PowerPoint 中打开。请先保存并关闭，再回来恢复。")
    expected_deck = entry.get("deck_sha256") or ""
    if expected_deck and sha256_file(deck) != expected_deck:
        raise RepairError("课件在修复后又被修改过，已停止恢复以避免覆盖新内容。")
    temporary = deck.with_name(f"{deck.name}.restore.tmp{deck.suffix or '.pptx'}")
    try:
        shutil.copy2(backup, temporary)
        if expected_backup and sha256_file(temporary) != expected_backup:
            raise RepairError("恢复副本校验失败，课件未被修改。")
        if (deck.parent / f"~${deck.name}").exists():
            raise RepairError("课件正在 PowerPoint 中打开。请先保存并关闭，再回来恢复。")
        if expected_deck and sha256_file(deck) != expected_deck:
            raise RepairError("课件在恢复过程中被修改，已停止恢复以避免覆盖新内容。")
        try:
            os.replace(temporary, deck)
        except OSError as error:
            raise RepairError(f"课件可能正在 PowerPoint 中打开，无法恢复（{type(error).__name__}）。") from error
    finally:
        temporary.unlink(missing_ok=True)
    recorded = True
    if store is not None:
        try:
            recorded = store.mark_repair_restored(entry["id"])
        except Exception:
            recorded = False
    return {"deck": str(deck), "backup": str(backup), "recorded": recorded}


def batch_relink(decks, source, store=None):
    """Link missing external videos named like *source* in several decks."""
    source = Path(source)
    if not source.is_file():
        raise RepairError("找不到要重新链接的视频文件。")
    if source.suffix.lower() not in VIDEO_EXTENSIONS:
        raise RepairError("请选择视频文件。")
    repaired = []
    skipped = []
    seen = set()
    for deck in decks:
        deck = Path(deck)
        key = str(deck.resolve()).casefold()
        if key in seen:
            continue
        seen.add(key)
        if not deck.is_file():
            skipped.append({"deck": str(deck), "reason": "找不到课件文件。"})
            continue
        if deck.suffix.lower() not in OPEN_XML_PRESENTATIONS:
            skipped.append({"deck": str(deck), "reason": "不是支持的 PowerPoint 课件格式。"})
            continue
        state = read_deck(deck)
        if state.check.status == "problem":
            skipped.append({"deck": str(deck), "reason": "无法读取课件结构。"})
            continue
        missing = [media for media in state.media
                   if media.location == "linked" and media.availability == "missing"
                   and media.name.casefold() == source.name.casefold()]
        if not missing:
            skipped.append({"deck": str(deck), "reason": "没有文件名相同的缺失外链视频。"})
            continue
        try:
            backup, target = repair_all(deck, missing, source)
        except (ValueError, OSError) as error:
            skipped.append({"deck": str(deck), "reason": str(error)})
            continue
        recorded = store is not None
        if recorded:
            try:
                record_repair(store, deck, backup, missing[0], source, target)
            except Exception:
                recorded = False
        repaired.append({
            "deck": str(deck),
            "backup": str(backup),
            "source": str(source),
            "count": len(missing),
            "recorded": recorded,
        })
    return {"source": str(source), "repaired": repaired, "skipped": skipped}
