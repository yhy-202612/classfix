"""Desktop Goose module: install, enable and tune the classroom pet."""

import sys

from PySide6.QtCore import Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDoubleSpinBox, QFileDialog, QGraphicsOpacityEffect, QLineEdit,
                               QMessageBox, QProgressBar, QSpinBox, QVBoxLayout, QWidget)

from ..desktop_goose import (DRAG_REACH, GOOSE_MOTION, goose_motion_value, helper_path,
                             original_goose_available, resolve_goose_folder)
from ..goose_install import GOOSE_PAGE, GooseInstallError, install_goose
from .glass import GlassButton, GlassSwitch
from .jobs import run_job
from .widgets import button, horizontal, label, panel
from .window import Page


class GoosePage(Page):
    goose_install_progress = Signal(str, int, int)

    def __init__(self, settings, save_values, on_runtime_changed=None, open_ai_settings=None):
        super().__init__("桌鹅", "启用课堂桌鹅和触摸键盘，管理安装、拖动、停步与预览。")
        self.values = settings
        self.save_values = save_values
        self.on_runtime_changed = on_runtime_changed
        self.open_ai_settings = open_ai_settings
        self.goose_busy = False

        card, content = panel()
        self.goose_controls = QWidget()
        controls = QVBoxLayout(self.goose_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.goose_opacity = QGraphicsOpacityEffect(self.goose_controls)
        self.goose_controls.setGraphicsEffect(self.goose_opacity)
        self.goose_enabled = GlassSwitch("启用桌鹅")
        self.goose_enabled.setChecked(settings.get("desktop_goose_enabled") == "1")
        self.goose_weekends = GlassSwitch("周末也按课程表外出")
        self.goose_weekends.setChecked(settings.get("desktop_goose_weekends") == "1")
        self.goose_debug = GlassSwitch("调试模式：忽略课程表")
        self.goose_debug.setChecked(settings.get("desktop_goose_debug_always_show") == "1")
        self.goose_debug.setToolTip("让桌鹅随时走动；PowerPoint 放映时会回窝休息。")
        self.touch_keyboard = GlassSwitch("编辑文字时弹出触摸键盘")
        self.touch_keyboard.setChecked(settings.get("touch_keyboard_enabled") == "1")
        controls.addWidget(self.goose_enabled)
        controls.addWidget(self.goose_weekends)
        controls.addWidget(self.goose_debug)
        row = horizontal()
        self.goose_folder = QLineEdit(settings.get("desktop_goose_folder", ""))
        self.goose_folder.setReadOnly(True)
        self.goose_folder.setPlaceholderText("解压后的 Desktop Goose v0.31 文件夹")
        row.addWidget(self.goose_folder, 1)
        self.goose_choose = button("选择文件夹…", self.choose_goose)
        row.addWidget(self.goose_choose)
        content.addLayout(row)
        actions = horizontal()
        self.goose_download = button("一键下载安装桌宠", self.download_goose, "primary")
        self.goose_import = button("导入桌鹅 ZIP…", self.import_goose, "link")
        actions.addWidget(self.goose_download)
        actions.addWidget(self.goose_import)
        actions.addStretch(1)
        content.addLayout(actions)
        actions = horizontal()
        actions.addWidget(button("官方下载页面", lambda: QDesktopServices.openUrl(QUrl(GOOSE_PAGE)), "link"))
        actions.addStretch()
        content.addLayout(actions)
        actions = horizontal()
        actions.addWidget(button("AI 服务设置…", self.open_ai, "link"))
        actions.addStretch()
        actions.addWidget(button("保存设置", self.save, "primary"))
        controls.addLayout(actions)
        self.goose_preview = GlassButton("预览桌鹅")
        self.goose_preview.setToolTip("在当前显示器上显示桌鹅 30 秒，不受课程表限制。")
        controls.addWidget(self.goose_preview, alignment=Qt.AlignmentFlag.AlignLeft)
        controls.addWidget(label("拖动", "strong"))
        _, default, minimum, maximum = GOOSE_MOTION[DRAG_REACH]
        self.drag_reach = QSpinBox()
        self.drag_reach.setAccessibleName("拖动时脚的最大距离")
        self.drag_reach.setRange(minimum, maximum)
        self.drag_reach.setSuffix(" 像素")
        self.drag_reach.setValue(goose_motion_value(settings, DRAG_REACH))
        drag_row = horizontal(8)
        drag_row.addWidget(label("脚离身体中心的最大距离"), 1)
        drag_row.addWidget(self.drag_reach)
        self.apply_drag = button("应用距离", self.save_drag_reach)
        drag_row.addWidget(self.apply_drag)
        controls.addLayout(drag_row)
        controls.addWidget(label(f"可调 {minimum}–{maximum} 像素，默认 {default}。数值越大，快速拖动时脚可以落得越远。", "muted"))
        self.drag_status = label("", "muted")
        self.drag_reach.valueChanged.connect(self.drag_status.clear)
        controls.addWidget(self.drag_status)
        controls.addWidget(self.goose_motion_panel(settings))
        content.addWidget(self.goose_controls)
        keyboard_row = horizontal()
        keyboard_row.addWidget(self.touch_keyboard)
        keyboard_row.addStretch()
        keyboard_row.addWidget(button("保存触控键盘设置", self.save_keyboard))
        content.addLayout(keyboard_row)
        self.goose_progress = QProgressBar()
        self.goose_progress.setAccessibleName("桌宠安装进度")
        self.goose_progress.hide()
        self.goose_install_progress.connect(self.paint_goose_progress, Qt.ConnectionType.QueuedConnection)
        content.addWidget(self.goose_progress)
        self.goose_availability = label("", "muted")
        content.addWidget(self.goose_availability)
        content.addWidget(label("启用时，Desktop Goose 会询问是否允许加载 EveTech 桌鹅模块。"
                                "只在信任当前安装包时点「是」；不确定可点「否」。", "muted"))
        self.goose_check_timer = QTimer(self)
        self.goose_check_timer.setInterval(2000)
        self.goose_check_timer.timeout.connect(self.refresh_goose_availability)
        self.goose_status = label("桌鹅使用「AI 服务」中选择的 API 和模型，或本机 Ollama。", "muted")
        self.goose_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.goose_status)
        self.body.addWidget(card)
        self.refresh_goose_availability()

    def open_ai(self):
        if self.open_ai_settings is not None:
            self.open_ai_settings()

    def save_keyboard(self):
        values = {"touch_keyboard_enabled": "1" if self.touch_keyboard.isChecked() else "0"}
        if not self.save_values(values):
            self.goose_status.setText("无法保存触控键盘设置，请检查数据目录的写入权限。")
            return False
        self.values.update(values)
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        self.goose_status.setText("触控键盘设置已保存。")
        return True

    def save_drag_reach(self):
        values = {DRAG_REACH: str(self.drag_reach.value())}
        if not self.save_values(values):
            self.drag_status.setText("保存失败，请检查本地数据目录。")
            return False
        self.values.update(values)
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        self.drag_status.setText(f"已应用，最大距离为 {self.drag_reach.value()} 像素。")
        return True

    def goose_motion_panel(self, settings):
        block = QWidget()
        content = QVBoxLayout(block)
        content.setContentsMargins(0, 4, 0, 0)
        content.addWidget(label("停步与驻足", "strong"))
        self.wander_status = label("Mod 尚未连接", "muted")
        self.wander_status.setTextFormat(Qt.TextFormat.PlainText)
        content.addWidget(self.wander_status)
        self.goose_stock_stop = GlassSwitch("使用 Desktop Goose 原版停步")
        self.goose_stock_stop.setChecked(settings.get("desktop_goose_stock_stop") == "1")
        content.addWidget(self.goose_stock_stop)
        self.goose_motion = {}
        for key, title in (
            ("desktop_goose_brake_ms", "全速减速时长"),
            ("desktop_goose_brake_falloff", "前段制动力"),
            ("desktop_goose_rest_min_ms", "最短驻足"),
            ("desktop_goose_rest_max_ms", "最长驻足"),
        ):
            _, _, minimum, maximum = GOOSE_MOTION[key]
            control = QSpinBox() if key.endswith("falloff") else QDoubleSpinBox()
            scale = 1 if key.endswith("falloff") else 1000
            control.setRange(minimum // scale if scale == 1 else minimum / scale,
                             maximum // scale if scale == 1 else maximum / scale)
            value = goose_motion_value(settings, key)
            control.setValue(value if scale == 1 else value / scale)
            if scale == 1000:
                control.setSingleStep(.1)
                control.setSuffix(" 秒")
            else:
                control.setSuffix("%")
                control.setSingleStep(5)
                control.setToolTip("数值越大，速度在前半段掉得越快。调低会增加滑行距离。")
            control.setAccessibleName(title)
            control.setDisabled(self.goose_stock_stop.isChecked())
            self.goose_stock_stop.toggled.connect(control.setDisabled)
            row = horizontal(8)
            row.addWidget(label(title), 1)
            row.addWidget(control)
            content.addLayout(row)
            self.goose_motion[key] = (control, scale)
        minimum, _ = self.goose_motion["desktop_goose_rest_min_ms"]
        maximum, _ = self.goose_motion["desktop_goose_rest_max_ms"]
        maximum.setMinimum(minimum.value())
        minimum.valueChanged.connect(maximum.setMinimum)
        actions = horizontal(8)
        actions.addWidget(button("应用停步参数", self.save_goose_motion))
        actions.addWidget(button("恢复 EveTech 默认停步", self.restore_goose_motion, "secondary"))
        self.goose_motion_status = label("", "muted")
        actions.addWidget(self.goose_motion_status, 1)
        content.addLayout(actions)
        return block

    def restore_goose_motion(self):
        self.goose_stock_stop.setChecked(False)
        for key, (control, scale) in self.goose_motion.items():
            default = GOOSE_MOTION[key][1]
            control.setValue(default if scale == 1 else default / scale)
        return self.save_goose_motion()

    def goose_motion_values(self):
        values = {key: str(round(control.value() * scale))
                  for key, (control, scale) in self.goose_motion.items()}
        values["desktop_goose_stock_stop"] = "1" if self.goose_stock_stop.isChecked() else "0"
        return values

    def save_goose_motion(self):
        values = self.goose_motion_values()
        if not self.save_values(values):
            self.goose_motion_status.setText("保存失败，请检查本地数据目录。")
            return
        self.values.update(values)
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        self.goose_motion_status.setText("已保存，下次停步生效。")
        return True

    def choose_goose(self):
        folder = QFileDialog.getExistingDirectory(self, "选择解压后的 Desktop Goose v0.31 文件夹",
                                                   self.goose_folder.text(),
                                                   QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog)
        if not folder:
            return
        folder = resolve_goose_folder(folder)
        if not folder:
            self.goose_status.setText("请选择完整解压的官方 Windows Desktop Goose v0.31 文件夹。")
            return
        self.goose_folder.setText(folder)
        self.goose_enabled.setChecked(True)
        self.refresh_goose_availability()
        self.goose_status.setText("已找到 Desktop Goose v0.31，点「保存设置」启用。")

    def download_goose(self):
        self.setup_goose()

    def import_goose(self):
        archive, _ = QFileDialog.getOpenFileName(self, "选择官方 Desktop Goose Windows ZIP",
                                                  "", "ZIP 压缩包 (*.zip)")
        if archive:
            self.setup_goose(archive)

    def refresh_goose_availability(self):
        # Rebuilds progress/availability widgets, so the web shell must repaint.
        self.content_changed.emit()
        windows = sys.platform == "win32"
        helper = helper_path()
        has_runtime = windows and helper.is_file() and helper.with_name("EveTechGooseMod.dll").is_file()
        has_goose = has_runtime and original_goose_available(self.goose_folder.text())
        enabled = has_goose and not self.goose_busy
        self.goose_controls.setEnabled(enabled)
        self.goose_opacity.setOpacity(1.0 if enabled else 0.5)
        for control in (self.goose_download, self.goose_import, self.goose_choose):
            control.setEnabled(windows and not self.goose_busy)
        if not windows:
            status = "桌宠仅支持 Windows。"
        elif not has_runtime:
            status = "缺少 EveTech 桌宠组件。请使用完整的 EveTech Windows 安装包。"
        elif not has_goose:
            status = "未检测到可用的 Desktop Goose v0.31，可一键下载安装或导入官方 ZIP。"
        else:
            status = "桌宠组件可用。"
        self.goose_availability.setText(status)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_goose_availability()
        self.goose_check_timer.start()

    def hideEvent(self, event):
        self.goose_check_timer.stop()
        super().hideEvent(event)

    def refresh_on_open(self):
        self.refresh_goose_availability()

    @Slot(str, int, int)
    def paint_goose_progress(self, phase, done, total):
        self.content_changed.emit()
        if not self.goose_busy:
            return
        if phase == "download" and total > 0:
            done = max(0, min(done, total))
            self.goose_progress.setRange(0, total)
            self.goose_progress.setValue(done)
            self.goose_progress.setFormat("下载中 · %p%")
            self.goose_status.setText(
                "正在从 itch.io 下载桌鹅… %d%% · %.1f / %.1f MB"
                % (min(100, done * 100 // total), done / 1048576.0, total / 1048576.0))
            return
        self.goose_progress.setRange(0, 0)
        self.goose_status.setText({"download": "正在从 itch.io 下载桌鹅…", "verify": "正在校验官方 ZIP…",
                                   "install": "正在解压并安装桌鹅…"}[phase])

    def setup_goose(self, archive=None):
        if self.goose_busy or sys.platform != "win32":
            return
        self.goose_busy = True
        self.refresh_goose_availability()
        self.goose_progress.setRange(0, 0)
        self.goose_progress.show()
        self.goose_status.setText("正在读取原始 ZIP…" if archive else "正在连接 itch.io…")
        report = self.goose_install_progress.emit

        def operation():
            try:
                return str(install_goose(archive, on_progress=report)), ""
            except GooseInstallError as error:
                return "", str(error)

        def finished(result):
            folder, error = result
            self.goose_busy = False
            self.goose_progress.hide()
            self.refresh_goose_availability()
            if error:
                self.goose_status.setText(error)
                return
            # First-time setup saves the verified files, not consent to launch a Mod.
            was_enabled = self.values.get("desktop_goose_enabled") == "1"
            enabled = was_enabled and folder == self.values.get("desktop_goose_folder")
            values = {"desktop_goose_folder": folder, "desktop_goose_enabled": "1" if enabled else "0"}
            if not self.save_values(values):
                self.goose_status.setText("桌鹅已下载，但 EveTech 保存设置失败。")
                return
            self.values.update(values)
            self.goose_folder.setText(folder)
            self.goose_enabled.setChecked(enabled)
            self.refresh_goose_availability()
            if was_enabled and not enabled and self.on_runtime_changed:
                self.on_runtime_changed(values)
            if not self.goose_controls.isEnabled():
                text = "官方桌鹅已安装，但 EveTech 桌宠组件仍不可用。"
            elif enabled:
                text = "桌鹅已安装，点「预览桌鹅」试试。"
            else:
                text = "桌鹅已安装，尚未启动。要使用，请勾选「启用桌鹅」并保存。"
            self.goose_status.setText(text)

        run_job(operation, finished, lambda name: finished(("", "桌鹅配置失败（" + name + "）。")))

    def save(self):
        values = {"desktop_goose_enabled": "1" if self.goose_enabled.isChecked() else "0",
                  "desktop_goose_weekends": "1" if self.goose_weekends.isChecked() else "0",
                  "desktop_goose_debug_always_show": "1" if self.goose_debug.isChecked() else "0",
                  "desktop_goose_folder": self.goose_folder.text(),
                  "touch_keyboard_enabled": "1" if self.touch_keyboard.isChecked() else "0"}
        values[DRAG_REACH] = str(self.drag_reach.value())
        values.update(self.goose_motion_values())
        if values["desktop_goose_enabled"] == "1" and not original_goose_available(values["desktop_goose_folder"]):
            self.goose_status.setText("请先选择解压后的 Desktop Goose v0.31 文件夹，再保存启用。")
            return False
        if not self.save_values(values):
            self.goose_status.setText("无法保存桌鹅设置，请检查数据目录的写入权限。")
            return False
        self.values.update(values)
        self.goose_status.setText("桌鹅设置已保存。")
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        return True
