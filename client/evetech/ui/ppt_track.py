"""PPT 跟踪分页：显示当前放映的课件，并汇总各模块对它的针对性操作。"""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .glass import GlassSwitch
from .widgets import button, clear, horizontal, label, panel
from .window import Page


class PptTrackPage(Page):
    def __init__(self, watcher, settings, save_values, build_operations):
        super().__init__("PPT 跟踪", "显示正在放映的课件，并把各模块对它的针对性操作汇总到一处。")
        self.watcher = watcher
        self.values = settings
        self.save_values = save_values
        self.build_operations = build_operations
        self.path = ""
        self.slide = 0
        self.status_text = ""
        self.slideshow_active = bool(getattr(watcher, "slideshow_active", False))
        self.enabled = settings.get("ppt_track_enabled", "1") != "0"

        switch_card, content = panel()
        row = horizontal(10)
        self.track_switch = GlassSwitch("启用 PPT 跟踪")
        self.track_switch.setChecked(self.enabled)
        row.addWidget(self.track_switch, 1)
        content.addLayout(row)
        content.addWidget(label("关闭后不显示当前放映的课件，也不汇总各模块的操作；其他模块本身不受影响。", "muted"))
        self.track_switch.toggled.connect(self.set_enabled)
        self.body.addWidget(switch_card)

        deck_card, content = panel()
        content.addWidget(label("当前放映", "heading"))
        self.deck = label("", "strong")
        content.addWidget(self.deck)
        self.deck_path = label("", "muted")
        self.deck_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.deck_path)
        self.deck_state = label("", "muted")
        content.addWidget(self.deck_state)
        actions = horizontal(8)
        actions.addWidget(button("刷新", self.refresh, "link"))
        self.reveal = button("打开所在文件夹", self.open_folder, "link")
        actions.addWidget(self.reveal)
        actions.addStretch(1)
        content.addLayout(actions)
        self.body.addWidget(deck_card)

        ops_card, content = panel()
        content.addWidget(label("针对性操作", "heading"))
        content.addWidget(label("各模块针对当前放映课件能做的事；不可用的操作会标注原因。", "muted"))
        self.ops_body = QWidget()
        self.ops_layout = QVBoxLayout(self.ops_body)
        self.ops_layout.setContentsMargins(0, 4, 0, 0)
        self.ops_layout.setSpacing(10)
        content.addWidget(self.ops_body)
        self.body.addWidget(ops_card)

        self.refresh()

    # ------------------------------------------------------------------ 外部信号
    def set_presentation(self, path, slide):
        self.path = str(path or "")
        self.slide = int(slide or 0)
        self.refresh()

    def set_status(self, text):
        self.status_text = str(text or "")
        self.refresh()

    def set_slideshow(self, active):
        self.slideshow_active = bool(active)
        self.refresh()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        value = "1" if self.enabled else "0"
        if self.save_values({"ppt_track_enabled": value}):
            self.values["ppt_track_enabled"] = value
        self.refresh()

    # ------------------------------------------------------------------ 刷新
    def refresh_on_open(self):
        self.refresh()

    def refresh(self):
        self.content_changed.emit()
        self.track_switch.blockSignals(True)
        self.track_switch.setChecked(self.enabled)
        self.track_switch.blockSignals(False)
        deck = self.path if self.enabled else ""
        if not self.enabled:
            self.deck.setText("PPT 跟踪已关闭")
            self.deck_path.setText("")
            self.deck_state.setText("打开上方开关即可恢复跟踪。")
            self.reveal.setEnabled(False)
        elif deck:
            self.deck.setText(Path(deck).name)
            self.deck_path.setText(deck)
            playing = "正在放映" if self.slideshow_active else "未在放映"
            page = " · 第 %d 页" % self.slide if self.slide else ""
            status = self.status_text or "正在监视 PowerPoint"
            self.deck_state.setText("%s%s · %s" % (playing, page, status))
            self.reveal.setEnabled(True)
        else:
            self.deck.setText("当前没有正在放映的课件")
            self.deck_path.setText("在 PowerPoint 中打开课件并开始放映后，这里会自动显示。")
            self.deck_state.setText(self.status_text or "等待 PowerPoint")
            self.reveal.setEnabled(False)
        self.paint_operations(deck)

    def paint_operations(self, deck):
        clear(self.ops_layout)
        for operation in self.build_operations(deck):
            block = QWidget()
            box = QVBoxLayout(block)
            box.setContentsMargins(0, 2, 0, 2)
            box.setSpacing(4)
            top = horizontal(10)
            top.addWidget(label(operation["module"], "tag", False))
            top.addWidget(label(operation["title"], "strong"), 1)
            box.addLayout(top)
            box.addWidget(label(operation["description"], "small"))
            actions = horizontal(8)
            run = button(operation["action"], operation["run"])
            run.setEnabled(bool(operation.get("enabled")))
            actions.addWidget(run)
            note = label("" if operation.get("enabled") else operation.get("reason", ""), "small")
            actions.addWidget(note, 1)
            box.addLayout(actions)
            self.ops_layout.addWidget(block)

    def open_folder(self):
        if not self.path:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.path).parent)))
