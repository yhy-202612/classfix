"""Repair history page: inspect backups, restore safely, and batch-relink videos."""
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QListWidget, QListWidgetItem, QMessageBox

from ..find import reveal
from ..repairs import RepairError, batch_relink, restore_repair
from .jobs import run_job
from .player import VIDEO_FILTER
from .video_library import DECK_FILTER
from .widgets import button, horizontal, label, panel
from .window import Page, enable_touch_scroll


class RepairCenterPage(Page):
    def __init__(self, store):
        super().__init__("本机修复中心",
                         "查看已改写的课件和备份，恢复原课件，或把同一个视频批量重新链接到多个课件。")
        self.store = store
        self.entries = []
        self.busy = False
        card, content = panel()
        self.summary = label("", "muted")
        content.addWidget(self.summary)
        actions = horizontal()
        self.restore_button = button("恢复原课件", self.restore_selected, "primary")
        self.open_deck_button = button("打开课件位置", self.open_deck, "secondary")
        self.open_backup_button = button("打开备份位置", self.open_backup, "secondary")
        self.refresh_button = button("刷新列表", self.refresh, "secondary")
        for item in (self.restore_button, self.open_deck_button, self.open_backup_button, self.refresh_button):
            actions.addWidget(item)
        actions.addStretch(1)
        content.addLayout(actions)
        self.body.addWidget(card)

        list_card, list_content = panel()
        list_content.addWidget(label("最近修复", "heading"))
        self.list = QListWidget()
        self.list.setMinimumHeight(300)
        self.list.setAccessibleName("本机修复记录")
        enable_touch_scroll(self.list)
        self.list.currentRowChanged.connect(self.selection_changed)
        list_content.addWidget(self.list)
        self.detail = label("选择一条记录查看详情。", "muted")
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        list_content.addWidget(self.detail)
        self.body.addWidget(list_card)

        batch_card, batch_content = panel()
        batch_content.addWidget(label("批量重链接", "heading"))
        batch_content.addWidget(label(
            "选择一个视频文件，再选择一个或多个课件；只会修复文件名相同的缺失外链视频。"
            "每个课件会单独保留修复前备份。", "muted"))
        self.batch_button = button("选择视频并批量重链…", self.choose_batch, "secondary")
        batch_content.addWidget(self.batch_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.batch_status = label("", "muted")
        batch_content.addWidget(self.batch_status)
        self.body.addWidget(batch_card)
        self.refresh()

    def refresh_on_open(self):
        self.refresh()

    def refresh(self):
        if self.store is None:
            self.entries = []
            self.summary.setText("本机数据库暂不可用，无法读取修复记录。")
        else:
            try:
                self.entries = self.store.repairs(limit=150)
            except Exception:
                self.entries = []
                self.summary.setText("无法读取修复记录，请稍后重试。")
            else:
                self.summary.setText(
                    f"本机共 {len(self.entries)} 条修复记录。恢复前会检查课件是否自修复后再被修改。")
        self.list.clear()
        for entry in self.entries:
            created = str(entry.get("created") or "").replace("T", " ")[:16]
            deck = Path(entry["deck"])
            backup = Path(entry["backup"])
            old_name = Path(str(entry["old_target"]).replace("\\", "/")).name or str(entry["old_target"])
            source_name = Path(entry["source"]).name
            state = "已恢复" if entry.get("restored") else "可恢复"
            text = (f"{created}  ·  {deck.name}  ·  第 {entry['slide']} 页  ·  "
                    f"{old_name} → {source_name}  ·  备份 {backup.name}  ·  {state}")
            item = QListWidgetItem(text)
            item.setToolTip(
                f"课件：{entry['deck']}\n备份：{entry['backup']}\n"
                f"原视频：{entry['old_target']}\n替换为：{entry['source']}\n写入路径：{entry['new_target']}")
            self.list.addItem(item)
        if self.entries:
            self.list.setCurrentRow(0)
        else:
            self.selection_changed(-1)

    def _selected(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.entries):
            return self.entries[row]
        return None

    def selection_changed(self, _row):
        entry = self._selected()
        if entry is None:
            self.detail.setText("选择一条记录查看详情。")
            self.restore_button.setEnabled(False)
            self.open_deck_button.setEnabled(False)
            self.open_backup_button.setEnabled(False)
            return
        restored = entry.get("restored") or ""
        self.detail.setText(
            f"课件：{entry['deck']}\n备份：{entry['backup']}\n"
            f"原来的视频：{entry['old_target']}\n替换为：{entry['source']}\n"
            f"写入课件的路径：{entry['new_target']}\n"
            f"状态：{'已于 ' + str(restored).replace('T', ' ')[:16] + ' 恢复' if restored else '可恢复'}")
        self.restore_button.setEnabled(not restored and self.store is not None and not self.busy)
        self.open_deck_button.setEnabled(True)
        self.open_backup_button.setEnabled(True)

    def _open_path(self, path):
        path = Path(path)
        if not path.exists():
            QMessageBox.warning(self, "文件不存在", f"找不到文件：\n{path}")
            return
        if not reveal(path):
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent))):
                QMessageBox.warning(self, "无法打开", f"无法打开位置：\n{path.parent}")

    def open_deck(self):
        entry = self._selected()
        if entry is not None:
            self._open_path(entry["deck"])

    def open_backup(self):
        entry = self._selected()
        if entry is not None:
            self._open_path(entry["backup"])

    def restore_selected(self):
        entry = self._selected()
        if entry is None or entry.get("restored"):
            return
        answer = QMessageBox.question(
            self, "恢复原课件",
            f"将用备份还原课件：\n{Path(entry['deck']).name}\n\n"
            "恢复前会检查课件自修复后是否又被修改；如果已修改，将停止恢复以避免覆盖新内容。是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = restore_repair(self.store, entry)
        except (RepairError, OSError) as error:
            QMessageBox.warning(self, "无法恢复", str(error))
            self.refresh()
            return
        if result.get("recorded", True):
            QMessageBox.information(self, "已恢复", f"已恢复原课件：\n{Path(entry['deck']).name}")
        else:
            QMessageBox.warning(self, "已恢复但记录未更新",
                                "课件已恢复，但本机修复记录的状态未能保存。")
        self.refresh()

    def choose_batch(self):
        if self.busy:
            return
        source, _ = QFileDialog.getOpenFileName(self, "选择要重新链接的视频", "", VIDEO_FILTER)
        if not source:
            return
        decks, _ = QFileDialog.getOpenFileNames(self, "选择要修复的课件", "", DECK_FILTER)
        if not decks:
            return
        self.busy = True
        self.batch_button.setEnabled(False)
        self.batch_status.setText("正在批量重链，请稍候…")
        self.selection_changed(self.list.currentRow())

        def operation():
            try:
                return batch_relink([Path(path) for path in decks], Path(source), self.store), ""
            except RepairError as error:
                return None, str(error)
            except Exception:
                return None, "批量重链失败，请检查课件是否被占用或磁盘空间是否足够。"

        run_job(operation, self.batch_finished,
                lambda name: self.batch_finished((None, f"批量重链失败（{name}）。")))

    def batch_finished(self, outcome):
        result, error = outcome
        self.busy = False
        self.batch_button.setEnabled(True)
        if result is None:
            self.batch_status.setText(error or "批量重链失败。")
            QMessageBox.warning(self, "批量重链失败", error or "批量重链失败。")
            self.refresh()
            return
        repaired = result.get("repaired", [])
        skipped = result.get("skipped", [])
        message = f"已重链 {len(repaired)} 个课件，跳过 {len(skipped)} 个。"
        self.batch_status.setText(message)
        details = []
        for item in repaired:
            line = f"已修复：{Path(item['deck']).name}（{item['count']} 条）"
            if not item.get("recorded", True):
                line += " · 修复记录未保存"
            details.append(line)
        for item in skipped:
            details.append(f"跳过：{Path(item['deck']).name}：{item['reason']}")
        if details:
            QMessageBox.information(self, "批量重链结果", message + "\n\n" + "\n".join(details))
        self.refresh()
