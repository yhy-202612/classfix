"""PPT 跟踪分页：显示当前放映的课件，并汇总各模块对它的针对性操作。"""

from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QPlainTextEdit
from .. import ppt_menu
from ..windows_events import recent_powerpoint_log
from .jobs import run_job

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .glass import GlassSwitch
from .widgets import button, clear, horizontal, label, panel
from .window import Page


class PptTrackPage(Page):
    def __init__(self, watcher, settings, save_values, build_operations):
        super().__init__("PPT 跟踪", "启动、编辑或放映时均可查看进程和报错。")
        self.watcher = watcher
        self.values = settings
        self.save_values = save_values
        self.build_operations = build_operations
        self.pids = None
        self.monitoring = settings.get("monitor_enabled", "1") != "0"
        self.records = lambda *args: []
        self.transitions = []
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
        content.addWidget(label("后台监视负责捕获报错。关闭跟踪只隐藏本页信息。", "muted"))
        self.track_switch.toggled.connect(self.set_enabled)
        self.menu_button = button("设置课件右键跟踪", self.configure_menu, "link")
        content.addWidget(self.menu_button)
        self.body.addWidget(switch_card)

        deck_card, content = panel()
        self.process = label("", "heading")
        content.addWidget(self.process)
        self.deck = label("", "strong")
        content.addWidget(self.deck)
        self.deck_path = label("", "muted")
        self.deck_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.deck_path)
        self.deck_state = label("", "muted")
        content.addWidget(self.deck_state)
        actions = horizontal(8)
        actions.addWidget(button("刷新", self.refresh_on_open, "link"))
        self.reveal = button("打开所在文件夹", self.open_folder, "link")
        actions.addWidget(self.reveal)
        actions.addStretch(1)
        content.addLayout(actions)
        self.body.addWidget(deck_card)

        self.evidence, info = panel()
        info.addWidget(label("最近一次 PowerPoint 报错", "heading"))
        self.last_error = label("暂无本机报错记录。", "muted")
        self.last_error.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info.addWidget(self.last_error)
        actions = horizontal(8)
        self.logs = button("查看详细日志", self.show_log, "primary")
        self.inspect = button("检查打不开的课件", lambda: None, "secondary")
        actions.addWidget(self.logs)
        actions.addWidget(self.inspect)
        actions.addStretch(1)
        info.addLayout(actions)
        self.body.addWidget(self.evidence)

        ops_card, content = panel()
        content.addWidget(label("针对性操作", "heading"))
        content.addWidget(label("已打开的本地课件可直接检查，放映音量检查需要开始放映。", "muted"))
        self.ops_body = QWidget()
        self.ops_layout = QVBoxLayout(self.ops_body)
        self.ops_layout.setContentsMargins(0, 4, 0, 0)
        self.ops_layout.setSpacing(10)
        content.addWidget(self.ops_body)
        self.body.addWidget(ops_card)

        self.refresh()

    # ------------------------------------------------------------------ 外部信号
    def configure_menu(self):
        try:
            enable = not ppt_menu.installed()
            prompt = ("为当前用户添加或更新课件右键菜单「用 PowerPoint 打开并跟踪」？"
                      "默认打开方式保持不变。跟踪时仅在本机保存路径和错误原文。"
                      if enable else "移除当前用户的课件右键跟踪菜单？已有日志会保留。")
            if QMessageBox.question(self, "课件右键跟踪", prompt,
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            ppt_menu.configure(enable)
        except (OSError, ImportError, ValueError) as error:
            QMessageBox.warning(self, "右键菜单设置失败", str(error))
            return
        QMessageBox.information(self, "课件右键跟踪",
                                "已添加。Windows 11 请右键课件，选择「显示更多选项」。"
                                if enable else "已移除右键菜单。")

    def note(self, text):
        self.transitions.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S  ") + text)
        self.transitions = self.transitions[-80:]

    def set_monitoring(self, enabled):
        self.monitoring = enabled
        self.refresh()

    def set_processes(self, pids):
        self.pids = pids
        self.refresh()
        self.note(self.process.text())

    def on_error(self, error):
        self.note(f"PID {error.pid}  {error.title}\n{error.text}\n{error.cause}\n{error.action}")
        self.last_error.setProperty("live", True)
        self.last_error.setText(self.transitions[-1])
        self.content_changed.emit()

    def show_log(self):
        self.logs.setEnabled(False)
        self.logs.setText("读取日志中…")
        run_job(recent_powerpoint_log, self.display_log, lambda err: self.display_log("读取失败 " + err))

    def display_log(self, events):
        self.logs.setEnabled(True)
        self.logs.setText("查看详细日志")
        if getattr(self.window(), "current_key", "") != "ppt_track" or not self.enabled:
            return
        lines = [self.process.text(), self.deck.text(), self.deck_path.text(), self.deck_state.text(),
                 "本次监视", *self.transitions, "本机历史记录（可能来自不同课件）"]
        reports = [r.latest for kind in ("office_dialog", "office_event") for r in self.records(10, kind)]
        for report in sorted(reports, key=lambda r: r.time, reverse=True):
            lines.append(f"{report.time}  {report.title}  PID {report.facts.get('pid', '未知')}")
            lines.extend(f"{c.title}  {c.detail}" for c in report.checks)
            lines.extend(f"{f.evidence}\n{f.action}" for f in report.findings)
        lines.extend(["Windows Application · 近期相关事件，未必属于本次故障", events])
        text = "\n\n".join(lines)
        dialog = QDialog(self.window())
        dialog.setWindowTitle("PowerPoint 详细日志")
        dialog.resize(760, 520)
        box = QVBoxLayout(dialog)
        box.addWidget(label("日志可能含本机路径和文件名，分享前请检查。", "muted"))
        view = QPlainTextEdit(dialog)
        view.setReadOnly(True)
        view.setPlainText(text)
        box.addWidget(view)
        def export():
            path, _ = QFileDialog.getSaveFileName(dialog, "导出日志", "PowerPoint-log.txt", "文本 (*.txt)")
            if path:
                try:
                    Path(path).write_text(text, encoding="utf-8-sig")
                except OSError as exc:
                    QMessageBox.warning(dialog, "导出失败", str(exc))
        row = horizontal(8)
        row.addWidget(button("复制全部", lambda: QApplication.clipboard().setText(text)))
        row.addWidget(button("导出 TXT", export))
        row.addWidget(button("关闭", dialog.accept))
        box.addLayout(row)
        dialog.exec()
        dialog.deleteLater()

    def set_presentation(self, path, slide):
        if path != self.path:
            self.note("课件  " + (path or "未取得当前课件路径"))
        self.path = str(path or "")
        self.slide = int(slide or 0)
        self.refresh()

    def set_status(self, text):
        if self.status_text == text:
            return
        self.note(text)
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
        previous = self.records(1, "office_dialog")
        if previous and not self.last_error.property("live"):
            r = previous[0].latest
            self.last_error.setText(f"{r.time}  {r.title}\n{r.checks[0].detail}" if r.checks else r.title)
        self.refresh()

    def refresh(self):
        self.track_switch.blockSignals(True)
        self.track_switch.setChecked(self.enabled)
        self.track_switch.blockSignals(False)
        deck = self.path if self.enabled else ""
        self.evidence.setVisible(self.enabled)
        if not self.enabled:
            self.process.setText("跟踪已关闭")
        elif not self.monitoring:
            self.process.setText("后台监视已关闭，请在设置中启用")
        elif self.pids:
            self.process.setText("PowerPoint / WPS 演示正在运行 · PID " + ", ".join(map(str, self.pids)))
        elif self.pids == ():
            self.process.setText("当前会话未检测到 PowerPoint / WPS 演示进程")
        else:
            self.process.setText("PowerPoint / WPS 演示进程状态尚未确认")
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
            self.deck.setText("尚未取得课件路径" if self.pids else "当前没有正在放映的课件")
            self.deck_path.setText("无需放映。打开或修复失败时，请查看下方报错和详细日志。")
            self.deck_state.setText(self.status_text or "等待 PowerPoint")
            self.reveal.setEnabled(False)
        self.paint_operations(deck)
        self.content_changed.emit()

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
