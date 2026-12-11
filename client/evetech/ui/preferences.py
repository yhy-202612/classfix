import json
import os
import sys

from PySide6.QtCore import QPoint, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog, QDoubleSpinBox,
                               QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QInputDialog,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .. import VERSION
from .. import cloud
from .. import delta
from ..ai import AIConfig, AIError, FEEDBACK, OLLAMA_URL, analyze, evidence, ollama_base, ollama_models, validate_config
from ..desktop_goose import (DEEPSEEK_MODEL, DEEPSEEK_URL, GOOSE_MOTION, goose_motion_value, helper_path,
                             original_goose_available, resolve_goose_folder)
from ..goose_install import GOOSE_PAGE, GooseInstallError, install_goose
from ..pptx import find_ffprobe
from ..startup import set_startup, startup_enabled
from ..update import (UpdateError, download, fetch_manifest, install_root, last_update_failure,
                      launch_updater, local_package_info, local_packages, stage, stage_patch,
                      update_cache_directory)
from .. import wallpaper
from .glass import GlassComboBox, GlassNavigation, GlassSwitch
from .jobs import run_job
from .theme import THEMES, apply_goose_theme, apply_theme
from .theme_transition import ThemeTransition
from .web_controls import load_settings_controls
from .widgets import button, horizontal, label, panel
from .window import Page


def valid_phone(text):
    text = str(text or "").strip()
    return len(text) == 11 and text.isdigit() and text[0] == "1" and text[1] in "3456789"


class SettingsPage(Page):
    goose_install_progress = Signal(str, int, int)

    def __init__(self, app, settings, save, location, on_runtime_changed=None, account=None,
                 on_account_changed=None):
        super().__init__("设置", "调整外观、课堂监视和桌鹅。")
        self.app = app
        self.values = settings
        self.save_values = save
        self.on_runtime_changed = on_runtime_changed
        self.account = account if account is not None else cloud.Account.from_settings(settings)
        # 登录态变化时通知外部（右上角账号栏要跟着刷新）
        self.on_account_changed = on_account_changed or (lambda: None)
        self.theme_transition = None
        self.native_options = []
        background, content = panel()
        content.addWidget(label("后台监视", "heading"))
        content.addWidget(label("EveTech 常驻系统托盘。课件检测在后台完成，只有发现问题时才显示右下角提示。", "muted"))
        self.monitor = GlassSwitch("监视 PowerPoint 课件、报错和放映中的视频")
        self.monitor.setChecked(settings.get("monitor_enabled", "1") != "0")
        self.media_etw = GlassSwitch("播放出现异常时短时追踪（ETW，最长 8 秒）")
        self.media_etw.setChecked(settings.get("media_etw", "1") != "0")
        self.media_etw.setToolTip("仅追踪确认的 PowerPoint 进程，证据保存在本机诊断记录。Windows 权限不足时会跳过。")
        self.memory_alerts = GlassSwitch("系统内存持续偏高时提醒")
        self.memory_alerts.setChecked(settings.get("memory_alerts", "1") != "0")
        self.startup = GlassSwitch("登录 Windows 后自动启动 EveTech")
        self.startup.setChecked(startup_enabled())
        threshold_block = QWidget()
        threshold_row = QHBoxLayout(threshold_block)
        threshold_row.setContentsMargins(0, 0, 0, 0)
        threshold_row.addWidget(label("声音过低提示阈值", "strong"))
        self.threshold = QSpinBox()
        self.threshold.setRange(5, 80)
        self.threshold.setSuffix("%")
        self.threshold.setValue(int(settings.get("low_volume_threshold", "25")))
        threshold_row.addWidget(self.threshold)
        threshold_row.addStretch()
        content.addWidget(self.monitor)
        self.event_log_status = label("Windows 事件订阅尚未就绪。", "muted")
        content.addWidget(self.event_log_status)
        content.addWidget(self.media_etw)
        content.addWidget(self.memory_alerts)
        content.addWidget(self.startup)
        content.addWidget(threshold_block)
        self.native_options.extend((threshold_block, self.media_etw, self.memory_alerts))
        self.body.addWidget(background)
        media, content = panel()
        content.addWidget(label("媒体检测", "heading"))
        row = horizontal()
        self.path = QLineEdit(settings.get("ffprobe", ""))
        self.path.setPlaceholderText("自动查找程序目录、tools 目录及 PATH")
        row.addWidget(self.path, 1)
        row.addWidget(button("选择 FFprobe…", self.choose))
        content.addLayout(row)
        self.detected = label("", "muted")
        content.addWidget(self.detected)
        self.body.addWidget(media)

        self.ai_panel, content = panel()
        content.addWidget(label("AI 服务", "heading"))
        self.ai_provider = GlassComboBox()
        self.ai_provider.setAccessibleName("AI 服务")
        self.ai_provider.addItem("自己的 API / DeepSeek", "api")
        self.ai_provider.addItem("本机 Ollama", "ollama")
        self.ai_provider.setCurrentIndex(1 if settings.get("ai_provider") == "ollama" else 0)
        content.addWidget(self.ai_provider)

        self.api_fields = QWidget()
        api = QVBoxLayout(self.api_fields)
        api.setContentsMargins(0, 0, 0, 0)
        self.url = self.field(api, "Chat Completions 请求地址", settings.get("ai_url", ""),
                              "https://服务地址/v1/chat/completions")
        self.model = self.field(api, "模型名称", settings.get("ai_model", ""), "服务提供的模型标识")
        self.secret = self.field(api, "API 密钥", "", "本次运行使用，也可由 EVETECH_AI_KEY 提供")
        self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.token = ""
        content.addWidget(self.api_fields)

        self.ollama_fields = QWidget()
        local = QVBoxLayout(self.ollama_fields)
        local.setContentsMargins(0, 0, 0, 0)
        self.ollama_url = self.field(local, "Ollama 本机地址", settings.get("ollama_url") or OLLAMA_URL, OLLAMA_URL)
        local.addWidget(label("本机模型", "strong"))
        row = horizontal()
        self.ollama_model = GlassComboBox()
        self.ollama_model.setAccessibleName("Ollama 本机模型")
        self.ollama_model.setPlaceholderText("点击「刷新模型」读取本机列表")
        self.ollama_model.setSizeAdjustPolicy(GlassComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        if settings.get("ollama_model"):
            self.ollama_model.addItem(settings["ollama_model"], settings["ollama_model"])
            self.ollama_model.setCurrentIndex(0)
        self.ollama_refresh = button("刷新模型", self.refresh_ollama_models)
        row.addWidget(self.ollama_model, 1)
        row.addWidget(self.ollama_refresh)
        local.addLayout(row)
        self.ollama_status = label("请先打开 Ollama。圈屏问答需要支持图片输入的模型。", "muted")
        local.addWidget(self.ollama_status)
        content.addWidget(self.ollama_fields)
        self.ai_provider.currentIndexChanged.connect(self.show_ai_provider)
        self.show_ai_provider()

        row = horizontal()
        row.addWidget(button("保存 AI 设置", self.save_ai, "primary"))
        self.ai_status = label("", "muted")
        row.addWidget(self.ai_status, 1)
        content.addLayout(row)
        self.body.addWidget(self.ai_panel)

        self.goose_panel, content = panel()
        apply_goose_theme(self.goose_panel)
        content.addWidget(label("桌宠", "heading"))
        self.goose_busy = False
        self.goose_controls = QWidget()
        controls = QVBoxLayout(self.goose_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.goose_opacity = QGraphicsOpacityEffect(self.goose_controls)
        self.goose_controls.setGraphicsEffect(self.goose_opacity)
        self.goose_enabled = QCheckBox("启用桌鹅")
        self.goose_enabled.setChecked(settings.get("desktop_goose_enabled") == "1")
        self.goose_weekends = QCheckBox("周末也按课程表外出")
        self.goose_weekends.setChecked(settings.get("desktop_goose_weekends") == "1")
        self.goose_debug = QCheckBox("调试模式：忽略课程表")
        self.goose_debug.setChecked(settings.get("desktop_goose_debug_always_show") == "1")
        self.goose_debug.setToolTip("让桌鹅随时走动；PowerPoint 放映时会回窝休息。")
        self.touch_keyboard = QCheckBox("编辑文字时弹出触摸键盘")
        self.touch_keyboard.setChecked(settings.get("touch_keyboard_enabled") == "1")
        controls.addWidget(self.goose_enabled)
        controls.addWidget(self.goose_weekends)
        controls.addWidget(self.goose_debug)
        controls.addWidget(self.touch_keyboard)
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
        content.addLayout(actions)
        actions = horizontal()
        actions.addWidget(button("官方下载页面", lambda: QDesktopServices.openUrl(QUrl(GOOSE_PAGE)), "link"))
        actions.addStretch()
        content.addLayout(actions)
        actions = horizontal()
        actions.addWidget(button("配置 DeepSeek…", self.use_deepseek, "link"))
        actions.addStretch()
        actions.addWidget(button("保存设置", self.save_goose))
        controls.addLayout(actions)
        self.goose_preview = QPushButton("预览桌鹅")
        self.goose_preview.setToolTip("在当前显示器上显示桌鹅 30 秒，不受课程表限制。")
        controls.addWidget(self.goose_preview, alignment=Qt.AlignmentFlag.AlignLeft)
        controls.addWidget(self.goose_motion_panel(settings))
        content.addWidget(self.goose_controls)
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
        self.goose_status = label("问桌鹅会使用「AI 设置」里的 Ollama 模型或 DeepSeek 密钥。", "muted")
        self.goose_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.goose_status)
        self.body.addWidget(self.goose_panel)

        appearance, content = panel(22, 13)
        heading = horizontal(8)
        heading.addWidget(label("外观与数据", "heading"), 1)
        self.appearance_examples = button("交互效果示例 ↗", self.open_examples, "link")
        heading.addWidget(self.appearance_examples)
        content.addLayout(heading)
        self.theme = GlassComboBox()
        for key, (name, colors) in THEMES.items():
            swatch = QPixmap(16, 16)
            swatch.fill(QColor(colors["solid"]))
            self.theme.addItem(QIcon(swatch), name, key)
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.get("theme", "light"))))
        self.theme.setAccessibleName("配色")
        self.material = GlassComboBox()
        self.material.addItem("液态玻璃", "glass")
        self.material.addItem("经典", "classic")
        self.material.setCurrentIndex(1 if settings.get("ui_material") == "classic" else 0)
        self.material.setAccessibleName("外观样式")
        for title, control in (("主题色", self.theme), ("控件样式", self.material)):
            field = QWidget()
            appearance_row = QHBoxLayout(field)
            appearance_row.setContentsMargins(0, 0, 0, 0)
            appearance_row.addWidget(label(title, "strong"), 1)
            control.setMinimumWidth(178)
            appearance_row.addWidget(control)
            content.addWidget(field)
            self.native_options.append(field)
        footer = horizontal()
        footer.addWidget(label(f"诊断记录位置 · {location}", "small"), 1)
        self.appearance_apply = button("应用外观", self.save_appearance)
        footer.addWidget(self.appearance_apply)
        content.addLayout(footer)
        self.appearance_status = label("", "muted")
        self.appearance_status.hide()
        content.addWidget(self.appearance_status)
        self.body.insertWidget(0, appearance)
        wallpaper_settings = self.wallpaper_panel(settings)
        self.body.addWidget(wallpaper_settings)
        self.body.addWidget(self.account_panel(self.account))

        self.pending = None
        self.progress = {"done": 0, "total": 0}
        self.ticker = QTimer(self)
        self.ticker.setInterval(400)
        self.ticker.timeout.connect(self.paint_progress)
        updates = self.update_panel(settings)
        self.body.addWidget(updates)

        self.native_sections = QFrame()
        self.native_sections.setObjectName("SegmentBar")
        shortcuts = QHBoxLayout(self.native_sections)
        shortcuts.setContentsMargins(5, 4, 5, 4)
        shortcuts.setSpacing(3)
        group = QButtonGroup(self.native_sections)
        lens = GlassNavigation(self.native_sections)
        section_widgets = (
            ("appearance", "外观", appearance), ("monitor", "后台监视", background),
            ("goose", "桌鹅", self.goose_panel), ("ai", "AI 服务", self.ai_panel),
            ("wallpaper", "壁纸", wallpaper_settings), ("updates", "更新", updates),
        )
        self.section_widgets = {key: section for key, _, section in section_widgets}
        self.active_section = "appearance"
        for key, title, section in section_widgets:
            item = button(title, lambda _checked=False, target=key: self.open_section(target), "segment")
            item.setCheckable(True)
            item.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            group.addButton(item)
            shortcuts.addWidget(item)
            if section is appearance:
                item.setChecked(True)
                lens.select(item)
        group.buttonClicked.connect(lens.select)
        self.control_slot = QWidget()
        self.control_layout = QVBoxLayout(self.control_slot)
        self.control_layout.setContentsMargins(0, 0, 0, 0)
        self.control_layout.setSpacing(0)
        self.control_layout.addWidget(self.native_sections, alignment=Qt.AlignmentFlag.AlignLeft)
        self.body.insertWidget(0, self.control_slot)
        self.controls_view = self.controls_bridge = None
        self.controls_ready = False
        self.controls_start = QTimer(self)
        self.controls_start.setSingleShot(True)
        self.controls_start.timeout.connect(self.start_controls)
        self.controls_start.start(0)

        row = horizontal()
        row.addWidget(button("保存设置", self.save, "primary"))
        self.message = label("", "muted")
        row.addWidget(self.message, 1)
        self.body.addLayout(row)
        self.refresh_on_open()

    def start_controls(self):
        if self.controls_view is None and self.values.get("ui_material") != "classic":
            self.controls_view, self.controls_bridge = load_settings_controls(
                self.control_slot, install_root() / "examples" / "controls.html", self,
            )
            if self.controls_view is not None:
                self.control_layout.addWidget(self.controls_view)
                bridge = self.controls_bridge
                bridge.available.connect(self.controls_available)
                bridge.section_requested.connect(self.open_section)
                bridge.monitoring_changed.connect(self.set_monitoring)
                bridge.examples_requested.connect(self.open_examples)
                bridge.update_requested.connect(self.check_web_update)
                self.controls_view.page().renderProcessTerminated.connect(self.controls_terminated)
        self.sync_controls()

    def controls_available(self):
        self.controls_ready = True
        self.sync_controls()

    def controls_terminated(self, _status, _code):
        self.controls_ready = False
        self.sync_controls()

    def sync_controls(self):
        ready = self.controls_ready and self.values.get("ui_material") != "classic"
        self.native_sections.setVisible(not ready)
        self.appearance_examples.setVisible(not ready)
        self.appearance_apply.setVisible(not ready)
        self.monitor.setVisible(not ready)
        for field in self.native_options:
            field.setVisible(not ready)
        if self.controls_view is not None:
            self.controls_view.setVisible(ready)
            color = self.app.palette().window().color()
            self.controls_view.page().setBackgroundColor(color)
            self.controls_bridge.state.emit({
                "section": self.active_section,
                "monitor": self.monitor.isChecked(),
                "etw": self.media_etw.isChecked(),
                "memory": self.memory_alerts.isChecked(),
                "threshold": self.threshold.value(),
                "theme": self.theme.currentData(),
                "material": self.material.currentData(),
                "themes": [{"value": key, "label": name} for key, (name, _) in THEMES.items()],
                "background": color.name(),
                "dark": color.lightness() < 128,
            })

    def open_section(self, key):
        if key in self.section_widgets:
            self.active_section = key
            at_controls = self.controls_ready and self.values.get("ui_material") != "classic"
            self.scroll_to(self.control_slot if at_controls and key == "appearance" else self.section_widgets[key])
            self.sync_controls()

    def set_monitoring(self, enabled):
        values = {"monitor_enabled": "1" if enabled else "0"}
        if self.save_values(values):
            self.values.update(values)
            self.monitor.setChecked(enabled)
            if self.on_runtime_changed:
                self.on_runtime_changed(values)
        self.sync_controls()

    def save_web_monitoring(self, threshold, etw, memory):
        if not self.threshold.minimum() <= threshold <= self.threshold.maximum():
            return False
        values = {"low_volume_threshold": str(threshold), "media_etw": "1" if etw else "0",
                  "memory_alerts": "1" if memory else "0"}
        if not self.save_values(values):
            return False
        self.values.update(values)
        self.threshold.setValue(threshold)
        self.media_etw.setChecked(etw)
        self.memory_alerts.setChecked(memory)
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        self.sync_controls()
        return True

    def apply_web_appearance(self, theme, material, x, y):
        theme_index = self.theme.findData(theme)
        material_index = self.material.findData(material)
        if theme_index < 0 or material_index < 0:
            return False
        if self.theme_transition is not None and self.theme_transition.view is not None:
            return False
        self.theme.setCurrentIndex(theme_index)
        self.material.setCurrentIndex(material_index)
        origin = self.controls_view.mapToGlobal(QPoint(x, y))
        return self.save_appearance(sweep_origin=origin)

    def check_web_update(self):
        self.open_section("updates")
        if self.pending is None and self.update_button.isEnabled():
            self.check_update()

    def scroll_to(self, section):
        ancestor = self.parentWidget()
        while ancestor is not None and not isinstance(ancestor, QScrollArea):
            ancestor = ancestor.parentWidget()
        if ancestor is not None:
            ancestor.verticalScrollBar().setValue(section.mapTo(self, section.rect().topLeft()).y() - 12)

    def open_examples(self):
        index = install_root() / "examples" / "index.html"
        if not index.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(index))):
            QMessageBox.warning(self, "交互效果示例", "无法打开示例。请检查完整发布包的 examples 文件夹。")

    def goose_motion_panel(self, settings):
        block = QWidget()
        content = QVBoxLayout(block)
        content.setContentsMargins(0, 4, 0, 0)
        content.addWidget(label("停步与驻足", "strong"))
        self.goose_stock_stop = QCheckBox("使用 Desktop Goose 原版停步")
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
        self.goose_motion_status = label("", "muted")
        actions.addWidget(self.goose_motion_status, 1)
        content.addLayout(actions)
        return block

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
        self.goose_motion_status.setText("已应用。")

    def wallpaper_panel(self, settings):
        block, content = panel()
        content.addWidget(label("桌面壁纸", "heading"))
        content.addWidget(label("极光天幕 2.3", "strong"))
        content.addWidget(label("极光随 EveTech 提供，由 Lively 播放。可在 Lively 的性能设置里启用全屏暂停。", "muted"))
        row = horizontal()
        self.aurora_apply = button("应用极光", lambda: self.run_wallpaper(wallpaper.apply_aurora), "primary")
        self.lively_open = button("打开 Lively", lambda: self.run_wallpaper(wallpaper.open_lively))
        row.addWidget(self.aurora_apply)
        row.addWidget(self.lively_open)
        row.addWidget(button("导出壁纸 ZIP…", self.export_aurora))
        row.addStretch()
        content.addLayout(row)
        content.addWidget(button("Lively 官网", lambda: QDesktopServices.openUrl(QUrl(wallpaper.LIVELY_SITE)), "link"),
                          alignment=Qt.AlignmentFlag.AlignLeft)
        content.addWidget(label("Bing 每日壁纸", "strong"))
        content.addWidget(label("由微软的 Bing 壁纸应用每日更换。查看每日图片前，可先在 Lively 暂停动态壁纸。", "muted"))
        row = horizontal()
        self.bing_open = button("启动 Bing 壁纸", lambda: self.run_wallpaper(wallpaper.launch_bing))
        row.addWidget(self.bing_open)
        row.addWidget(button("微软官方下载", lambda: QDesktopServices.openUrl(QUrl(wallpaper.BING_SITE)), "link"))
        row.addWidget(button("Windows 聚焦设置", self.open_background_settings, "link"))
        row.addStretch()
        content.addLayout(row)
        self.bing_at_login = GlassSwitch("EveTech 随 Windows 启动时，同时启动 Bing 壁纸")
        self.bing_at_login.setChecked(settings.get("wallpaper_bing_at_login") == "1")
        content.addWidget(self.bing_at_login)
        self.wallpaper_status = label("", "muted")
        content.addWidget(self.wallpaper_status)
        self.bing_at_login.toggled.connect(self.save_bing_startup)
        return block

    def run_wallpaper(self, operation):
        buttons = (self.aurora_apply, self.lively_open, self.bing_open)
        for widget in buttons:
            widget.setEnabled(False)
        self.wallpaper_status.setText("正在启动壁纸应用…")

        def job(dependency=None):
            try:
                if dependency is not None:
                    wallpaper.install_wallpaper_dependency(dependency.key)
                return operation()
            except wallpaper.WallpaperDependencyMissing as error:
                if dependency is not None:
                    return f"安装已结束，但仍无法找到 {error.name}。请检查安装结果后再重试。"
                return error
            except wallpaper.WallpaperError as error:
                return str(error)
            except OSError:
                return "启动壁纸应用失败。请检查 Windows 登录会话和应用是否可用。"

        def finished(text):
            for widget in buttons:
                widget.setEnabled(True)
            self.wallpaper_status.setText(text)

        def failed(_name):
            finished("壁纸操作失败，请稍后重试。")

        def checked(result):
            if not isinstance(result, wallpaper.WallpaperDependencyMissing):
                finished(result)
                return
            answer = QMessageBox.question(
                self, "安装壁纸依赖",
                f"未找到 {result.name}。是否通过 Windows 程序包管理器（WinGet）下载并安装？\n\n"
                "请按安装器提示操作。安装完成后，EveTech 会再次尝试启用壁纸。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                finished(f"已取消安装 {result.name}。也可使用面板上的官方下载链接。")
                return
            self.wallpaper_status.setText(f"正在下载并安装 {result.name}，请留意安装器窗口…")
            run_job(lambda: job(result), finished, failed)

        run_job(job, checked, failed)

    def export_aurora(self):
        path, _filter = QFileDialog.getSaveFileName(self, "导出极光壁纸", "AuroraSky-Lively.zip", "ZIP 文件 (*.zip)")
        if not path:
            return
        try:
            wallpaper.export_aurora(path)
        except wallpaper.WallpaperError as error:
            self.wallpaper_status.setText(str(error))
        except OSError:
            self.wallpaper_status.setText("无法保存 ZIP，请选择有写入权限的文件夹。")
        else:
            self.wallpaper_status.setText("已导出。把 ZIP 拖入 Lively 的壁纸库，选择极光天幕即可。")

    def open_background_settings(self):
        if QDesktopServices.openUrl(QUrl(wallpaper.WINDOWS_BACKGROUND)):
            self.wallpaper_status.setText("在 Windows 的「个性化背景」中选择「Windows 聚焦」。")
        else:
            self.wallpaper_status.setText("无法打开背景设置。可从 Windows 设置进入「个性化 → 背景」。")

    def save_bing_startup(self, enabled):
        key = "wallpaper_bing_at_login"
        value = "1" if enabled else "0"
        if self.save_values({key: value}):
            self.values[key] = value
            if enabled and not startup_enabled():
                self.wallpaper_status.setText("已保存。还需开启本页「登录 Windows 后自动启动 EveTech」。")
            else:
                self.wallpaper_status.setText("Bing 壁纸登录设置已保存。")
            return
        previous = self.bing_at_login.blockSignals(True)
        self.bing_at_login.setChecked(self.values.get(key) == "1")
        self.bing_at_login.blockSignals(previous)
        self.wallpaper_status.setText("无法保存 Bing 壁纸登录设置。")

    # ---------------------------------------------------------------- 账号与积分

    def account_panel(self, account):
        block, content = panel()
        content.addWidget(label("账号与积分（云端 AI 诊断）", "heading"))
        content.addWidget(label(
            "登录后用积分调用云端 AI 诊断，每次 1~2 积分（视频诊断 2 分），每天赠送 %d 分。"
            "不登录也可以填自己的 API 密钥直连分析，不消耗积分。"
            % max(1, account.daily_grant or 5), "muted"))
        self.account_state = label(self.account_text(), "strong")
        content.addWidget(self.account_state)
        row = horizontal()
        self.phone = QLineEdit(account.phone if account.signed_in else "")
        self.phone.setPlaceholderText("11 位手机号")
        self.phone.setMaximumWidth(170)
        row.addWidget(self.phone)
        self.code_button = button("发送验证码", self.send_code)
        row.addWidget(self.code_button)
        self.code = QLineEdit()
        self.code.setPlaceholderText("验证码")
        self.code.setMaximumWidth(110)
        row.addWidget(self.code)
        row.addWidget(button("登录", self.do_login, "primary"))
        row.addStretch()
        content.addLayout(row)
        actions = horizontal()
        actions.addWidget(button("刷新积分", self.refresh_points))
        actions.addWidget(button("退出登录", self.sign_out))
        actions.addStretch()
        content.addLayout(actions)
        self.account_message = label("", "muted")
        content.addWidget(self.account_message)
        self.cooldown = QTimer(self)
        self.cooldown.setInterval(1000)
        self.cooldown.timeout.connect(self.tick_cooldown)
        self.cooldown_left = 0
        return block

    def account_text(self):
        account = self.account
        if not account.signed_in:
            return "当前未登录 · 云端诊断不可用（仍可使用自己的 API 密钥）"
        return "已登录 %s · 剩余 %d 积分" % (account.phone or "本机账号", account.points)

    def paint_account(self):
        self.account_state.setText(self.account_text())

    def tick_cooldown(self):
        self.cooldown_left -= 1
        if self.cooldown_left <= 0:
            self.cooldown.stop()
            self.code_button.setEnabled(True)
            self.code_button.setText("发送验证码")
        else:
            self.code_button.setText("%d 秒后可重发" % self.cooldown_left)

    def send_code(self):
        phone = self.phone.text().strip()
        if not valid_phone(phone):
            self.account_message.setText("请输入 11 位手机号。")
            return
        self.account_message.setText("正在发送验证码…")
        self.code_button.setEnabled(False)

        def done(result):
            self.account_message.setText("验证码已发送至 %s，5 分钟内有效。" % result.get("masked", phone))
            self.cooldown_left = int(result.get("retryAfter") or 60)
            self.code_button.setText("%d 秒后可重发" % self.cooldown_left)
            self.cooldown.start()

        def failed(name):
            self.code_button.setEnabled(True)
            self.code_button.setText("发送验证码")
            self.account_message.setText("发送失败（%s）。请检查网络后重试。" % name)

        run_job(lambda: self.guard_cloud(lambda: cloud.request_code(self.account, phone)), done, failed)

    def guard_cloud(self, operation):
        """把云端异常折叠成 {error: 中文原因}，避免线程里只剩异常类名。"""
        try:
            return operation()
        except cloud.CloudError as error:
            return {"error": str(error)}

    def do_login(self):
        phone = self.phone.text().strip()
        code = self.code.text().strip()
        if not valid_phone(phone):
            self.account_message.setText("请输入 11 位手机号。")
            return
        if not code:
            self.account_message.setText("请输入收到的验证码。")
            return
        self.account_message.setText("正在登录…")
        account = self.account

        def operation():
            try:
                result = cloud.login(account, phone, code)
            except cloud.CloudError as error:
                return {"error": str(error)}
            cloud.profile(account)
            return result

        def done(result):
            if "error" in result:
                self.account_message.setText(result["error"])
                return
            values = account.as_settings()
            self.values.update(values)
            self.save_values(values)
            self.paint_account()
            self.on_account_changed()
            self.account_message.setText(
                ("已创建账号，赠送 %d 积分。" % account.points) if result.get("created")
                else "登录成功，剩余 %d 积分。" % account.points)

        run_job(operation, done, lambda name: self.account_message.setText("登录失败（%s）。" % name))

    def refresh_points(self):
        if not self.account.signed_in:
            self.account_message.setText("请先登录。")
            return
        self.account_message.setText("正在刷新积分…")

        def done(result):
            if isinstance(result, dict) and "error" in result:
                self.account_message.setText(result["error"])
                return
            self.paint_account()
            self.on_account_changed()
            granted = int(result.get("grantedToday") or 0)
            self.account_message.setText(
                "今日已赠送 %d 积分，当前 %d 积分。" % (granted, self.account.points)
                if granted else "当前 %d 积分。" % self.account.points)

        run_job(lambda: self.guard_cloud(lambda: cloud.profile(self.account)
                                         if self.account.signed_in else {"error": "请先登录。"}),
                done, lambda name: self.account_message.setText("刷新失败（%s）。" % name))

    def sign_out(self):
        self.account.token = ""
        self.account.points = 0
        self.values.update({"cloud_token": ""})
        self.save_values({"cloud_token": ""})
        self.paint_account()
        self.on_account_changed()
        self.account_message.setText("已退出登录。云端诊断不可用，仍可使用自己的 API 密钥。")

    # ---------------------------------------------------------------- 软件更新

    def update_panel(self, settings):
        block, content = panel()
        content.addWidget(label("软件更新", "heading"))
        self.update_current = label("", "muted")
        content.addWidget(self.update_current)
        row = horizontal()
        self.update_button = button("检查更新", self.check_update)
        self.local_button = button("从文件更新…", self.update_from_file)
        row.addWidget(self.update_button)
        row.addWidget(self.local_button)
        row.addStretch()
        content.addLayout(row)
        self.update_status = label("", "muted")
        content.addWidget(self.update_status)
        self.auto_check = GlassSwitch("启动时自动检查更新（每天一次）")
        self.auto_check.setChecked(settings.get("update_check", "1") != "0")
        content.addWidget(self.auto_check)
        self.refresh_update_label()
        return block

    def refresh_update_label(self):
        root = install_root()
        if getattr(sys, "frozen", False):
            text = "当前版本 %s · 安装目录 %s" % (VERSION, root)
        else:
            text = "当前版本 %s · 源码模式运行，自动替换仅打包版可用" % VERSION
        self.update_current.setText(text)
        problem = last_update_failure()
        if problem:
            self.update_status.setText(
                "⚠ %s\n也可以直接点「从文件更新…」选刚下载的完整包，绕过自动替换。" % problem)
            return
        packages = local_packages(root)[:3]
        if packages:
            self.update_status.setText("发现本地发布包：%s" % "、".join(item.name for item in packages))

    def refresh_update_button(self):
        self.update_button.setText("立即重启并更新" if self.pending else "检查更新")

    def busy(self, active, text=""):
        for widget in (self.update_button, self.local_button):
            widget.setEnabled(not active)
        if text:
            self.update_status.setText(text)
        if not active:
            self.refresh_update_button()

    def guarded(self, operation):
        """把更新过程中的异常折叠成 {error: 文案}，并返回闭包交给后台线程执行。

        这里必须返回可调用对象，不能当场执行：三个调用点都把返回值直接传给
        run_job()，若写成 return operation()，run_job 收到的就是 dict，
        后台线程执行 self.operation() 时会抛 TypeError: 'dict' object is not callable，
        界面只显示「更新过程中出错（TypeError）」，检查更新/下载/解压全废。
        """
        def run():
            try:
                return operation()
            except UpdateError as error:
                return {"error": str(error)}
            except OSError as error:
                return {"error": "文件操作失败：%s" % error}
        return run

    def check_update(self):
        if self.pending:
            self.ask_restart()
            return
        self.busy(True, "正在检查更新…")
        run_job(self.guarded(fetch_manifest), self.manifest_ready, self.failed)

    def manifest_ready(self, manifest):
        self.busy(False)
        if "error" in manifest:
            self.update_status.setText(manifest["error"])
            return
        if not manifest["available"]:
            self.update_status.setText("已是最新版本（清单版本 %s）。" % manifest["version"])
            return
        plan = delta.choose(manifest, install_root())
        notes = manifest["notes"] or "本次更新没有提供说明。"
        if plan["mode"] == "patch":
            notes = "%s\n\n（%s）" % (notes, plan["reason"])
        question = "发现新版本 %s（当前 %s）\n\n%s\n\n现在下载吗？" % (manifest["version"], VERSION, notes)
        if QMessageBox.question(self, "发现新版本", question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.start_download(manifest, plan=plan)
        else:
            self.update_status.setText("已跳过 %s。" % manifest["version"])

    def start_download(self, manifest, force_full=False, plan=None):
        if plan is None:
            if force_full:
                plan = {"mode": "full", "reason": "", "full_size": int(manifest["size"]),
                        "entry": {"url": manifest["url"], "sha256": manifest["sha256"],
                                  "size": manifest["size"]}}
            else:
                plan = delta.choose(manifest, install_root())
        entry = plan["entry"]
        self.pending_plan = plan
        self.pending_manifest = manifest
        if plan["mode"] == "full":
            self.used_fallback = bool(force_full)
        if plan["mode"] == "patch":
            name = "EveTech-%s-to-%s.patch.zip" % (plan["entry"].get("from") or "old", manifest["version"])
            self.progress.update(done=0, total=entry["size"])
            self.ticker.start()
            self.busy(True, "正在下载增量更新…")
        else:
            name = "EveTech-%s-Windows-x64.zip" % manifest["version"]
            self.progress.update(done=0, total=entry["size"])
            self.ticker.start()
            self.busy(True, "正在下载…")
        target = update_cache_directory() / name

        def operation():
            return download(entry["url"], target, entry["sha256"], entry["size"],
                            on_progress=lambda done, total: self.progress.update(
                                done=done, total=total or entry["size"]))

        run_job(self.guarded(operation),
                lambda result: self.download_ready(manifest, plan, result), self.failed)

    def paint_progress(self):
        done = self.progress["done"]
        total = self.progress["total"] or 0
        if total:
            self.update_status.setText("正在下载… %d%% · %.1f / %.1f MB"
                                       % (min(100, done * 100 // total), done / 1048576.0, total / 1048576.0))
        else:
            self.update_status.setText("正在下载… %.1f MB" % (done / 1048576.0))

    def download_ready(self, manifest, plan, result):
        self.ticker.stop()
        self.busy(False)
        if isinstance(result, dict) and "error" in result:
            if plan.get("mode") == "patch":
                self.used_fallback = True
                self.update_status.setText("%s 已改为下载完整包，请稍候…" % result["error"])
                self.start_download(manifest, force_full=True)
                return
            self.update_status.setText(result["error"])
            return
        if plan.get("mode") == "patch":
            self.staged(lambda path, version: stage_patch(path, version, current_version=VERSION),
                        (result, manifest["version"]), manifest["version"])
            return
        self.staged(stage, (result, manifest["version"]), manifest["version"])

    def staged(self, operation, arguments, version):
        self.busy(True, "正在准备安装文件…")

        def run_stage():
            return operation(*arguments)

        run_job(self.guarded(run_stage), lambda result: self.stage_ready(result, version), self.failed)

    def stage_ready(self, result, version):
        self.busy(False)
        if isinstance(result, dict) and "error" in result:
            plan = getattr(self, "pending_plan", None) or {}
            manifest = getattr(self, "pending_manifest", None)
            if plan.get("mode") == "patch" and manifest and not getattr(self, "used_fallback", False):
                self.used_fallback = True
                self.update_status.setText("%s 已改为下载完整包，请稍候…" % result["error"])
                self.start_download(manifest, force_full=True)
                return
            self.update_status.setText(result["error"])
            return
        _inner, script = result
        self.pending = {"version": version, "script": script}
        self.update_button.setText("立即重启并更新")
        self.update_status.setText("%s 已准备好，重启后完成安装。" % version)
        self.ask_restart()

    def ask_restart(self):
        if not self.pending:
            return
        text = ("EveTech 会先退出，然后自动替换文件并重新启动，大约十几秒。\n"
                "过程中不会再弹出任何命令行窗口，请不要手动干预。\n"
                "当前版本 %s → %s\n\n"
                "如果半分钟后没有自动打开，说明替换被系统拦下了："
                "请到下载页重新下载完整安装包，解压后覆盖安装目录即可。"
                % (VERSION, self.pending["version"]))
        if QMessageBox.question(self, "安装更新", text,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            if not launch_updater(self.pending["script"]):
                self.update_status.setText("当前环境不支持自动替换，请手动解压覆盖安装目录。")
                return
            # 必须走主窗口的完整退出流程（停监视器、隐藏托盘），
            # 只调 QApplication.quit() 时进程可能还活着，替换脚本等不到退出就会中止。
            quit_all = getattr(self.window(), "quit_application", None)
            if callable(quit_all):
                quit_all()
            else:
                QApplication.instance().quit()

    def update_from_file(self):
        file, _ = QFileDialog.getOpenFileName(self, "选择 EveTech 发布包", str(install_root()),
                                              "EveTech 发布包 (*.zip)")
        if not file:
            return
        try:
            info = local_package_info(file)
        except UpdateError as error:
            self.update_status.setText(str(error))
            return
        if not info["available"]:
            question = "这个包是 %s，不比当前 %s 新，仍要安装吗？" % (info["version"], VERSION)
            if QMessageBox.question(self, "版本确认", question,
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        if info["patch"]:
            if info["from"] and info["from"] != VERSION:
                self.update_status.setText("这个增量包是 %s → %s，本机是 %s，请改用完整包。"
                                           % (info["from"], info["version"], VERSION))
                return
            # 离线包不自动回落（没网可回落），失败就把原因直接说清楚
            self.pending_plan = {"mode": "patch"}
            self.pending_manifest = None
            self.used_fallback = True
            self.staged(lambda path, version: stage_patch(path, version, current_version=VERSION),
                        (file, info["version"]), info["version"])
            return
        self.pending_plan = {"mode": "full"}
        self.pending_manifest = None
        self.used_fallback = True
        self.staged(stage, (file, info["version"]), info["version"])

    def failed(self, name):
        self.ticker.stop()
        self.busy(False)
        self.update_status.setText("更新过程中出错（%s），请稍后再试。" % name)

    def field(self, panel_layout, title, initial, placeholder):
        panel_layout.addWidget(label(title, "strong"))
        line = QLineEdit(initial)
        line.setPlaceholderText(placeholder)
        panel_layout.addWidget(line)
        return line

    def choose(self):
        file, _ = QFileDialog.getOpenFileName(self, "选择 FFprobe", "", "FFprobe (ffprobe.exe)")
        if file:
            self.path.setText(file)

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

    @Slot(str, int, int)
    def paint_goose_progress(self, phase, done, total):
        if not self.goose_busy:
            return
        if phase == "download" and total > 0:
            self.goose_progress.setRange(0, total)
            self.goose_progress.setValue(done)
            self.goose_progress.setFormat("下载中 · %p%")
        else:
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

    def use_deepseek(self):
        key, accepted = QInputDialog.getText(self, "为桌鹅配置 DeepSeek",
                                             "DeepSeek API 密钥（仅本次会话）",
                                             QLineEdit.EchoMode.Password, self.secret.text())
        if not accepted:
            return
        self.ai_provider.setCurrentIndex(0)
        self.url.setText(DEEPSEEK_URL)
        self.model.setText(DEEPSEEK_MODEL)
        self.secret.setText(key)
        self.goose_status.setText("点「保存设置」应用 DeepSeek 配置。")

    def save_goose(self):
        self.save(from_desktop_pet=True)

    def config(self):
        token = self.token or os.environ.get("EVETECH_AI_KEY") or os.environ.get("CLASSFIX_AI_KEY", "")
        return AIConfig.from_settings(self.values, token)

    def show_ai_provider(self, _index=None):
        local = self.ai_provider.currentData() == "ollama"
        self.api_fields.setVisible(not local)
        self.ollama_fields.setVisible(local)

    def refresh_ollama_models(self):
        address = self.ollama_url.text().strip() or OLLAMA_URL
        try:
            base = ollama_base(address)
        except AIError as error:
            self.ollama_status.setText(str(error))
            return
        self.ollama_refresh.setEnabled(False)
        self.ollama_status.setText("正在读取 Ollama 本机模型…")

        def operation():
            try:
                return True, ollama_models(base)
            except AIError as error:
                return False, str(error)

        def finished(result):
            self.ollama_refresh.setEnabled(True)
            if (self.ollama_url.text().strip() or OLLAMA_URL) != address:
                self.ollama_status.setText("地址已修改，请重新刷新模型。")
                return
            success, models = result
            if not success:
                self.ollama_status.setText(models)
                return
            previous = self.ollama_model.currentData()
            self.ollama_model.clear()
            for name, capabilities in models.items():
                self.ollama_model.addItem(f"{name}（可读图）" if "vision" in capabilities else name, name)
            self.ollama_model.setCurrentIndex(self.ollama_model.findData(previous) if previous
                                              else 0 if len(models) == 1 else -1)
            if models:
                self.ollama_status.setText("请选择模型并保存 AI 设置。")
            else:
                self.ollama_status.setText("没有找到已下载的对话模型。请先在 Ollama 下载模型，再刷新。")

        run_job(operation, finished, lambda _name: finished((False, "读取模型列表失败，请重试。")))

    def ai_settings_values(self):
        values = {"ai_provider": self.ai_provider.currentData(), "ai_url": self.url.text().strip(),
                  "ai_model": self.model.text().strip(), "ollama_url": self.ollama_url.text().strip() or OLLAMA_URL,
                  "ollama_model": self.ollama_model.currentData() or ""}
        config = AIConfig.from_settings(values)
        if config.is_ollama or config.url or config.model:
            validate_config(config)
        return values

    def store_settings(self, values):
        if not self.save_values(values):
            return False
        self.values.update(values)
        self.token = self.secret.text().strip()
        return True

    def save_ai(self):
        try:
            values = self.ai_settings_values()
        except AIError as error:
            self.ai_status.setText(str(error))
            return
        if not self.store_settings(values):
            self.ai_status.setText("无法保存 AI 设置，请检查数据目录的写入权限。")
            return
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        self.ai_status.setText("AI 设置已保存。")

    def refresh_on_open(self):
        self.refresh_goose_availability()
        detected = find_ffprobe(self.values.get("ffprobe", ""))
        self.detected.setText(f"已找到 · {detected}" if detected else "尚未检测 · 当前找不到 FFprobe。")

    def appearance_values(self):
        return {"theme": self.theme.currentData(), "ui_material": self.material.currentData()}

    def apply_appearance(self, values):
        apply_theme(self.app, glass=values["ui_material"] == "glass", scheme=values["theme"])
        self.start_controls()

    def save_appearance(self, *, sweep_origin=None):
        values = self.appearance_values()
        saved = self.save_values(values)
        if saved:
            changed = values["theme"] != self.values.get("theme", "light")
            self.values.update(values)
            if changed and sweep_origin is not None and values["ui_material"] == "glass":
                if self.theme_transition is None:
                    self.theme_transition = ThemeTransition(self.window(), install_root() / "examples" / "sweep.html")
                if not self.theme_transition.start(sweep_origin, lambda: self.apply_appearance(values)):
                    self.apply_appearance(values)
            else:
                self.apply_appearance(values)
            self.appearance_status.setText("外观已保存。")
        else:
            self.appearance_status.setText("无法保存外观，请检查数据目录的写入权限。")
        self.appearance_status.show()
        return saved

    def save(self, *, from_desktop_pet=False):
        message = self.goose_status if from_desktop_pet else self.message
        values = {**self.appearance_values(), "ffprobe": self.path.text().strip(),
                  "monitor_enabled": "1" if self.monitor.isChecked() else "0",
                  "media_etw": "1" if self.media_etw.isChecked() else "0",
                  "memory_alerts": "1" if self.memory_alerts.isChecked() else "0",
                  "desktop_goose_enabled": "1" if self.goose_enabled.isChecked() else "0",
                  "desktop_goose_weekends": "1" if self.goose_weekends.isChecked() else "0",
                  "desktop_goose_debug_always_show": "1" if self.goose_debug.isChecked() else "0",
                  "desktop_goose_folder": self.goose_folder.text(),
                  "touch_keyboard_enabled": "1" if self.touch_keyboard.isChecked() else "0",
                  "low_volume_threshold": str(self.threshold.value()),
                  "update_check": "1" if self.auto_check.isChecked() else "0"}
        values.update(self.goose_motion_values())
        if values["ffprobe"] and not find_ffprobe(values["ffprobe"]):
            message.setText("The selected ffprobe.exe could not be found. Check the path."
                            if from_desktop_pet else "找不到指定的 ffprobe.exe，请检查路径。")
            return
        if self.goose_enabled.isChecked() and not original_goose_available(values["desktop_goose_folder"]):
            text = "Choose the extracted Desktop Goose v0.31 folder first."
            self.goose_status.setText(text)
            message.setText(text)
            return
        try:
            values.update(self.ai_settings_values())
        except AIError as error:
            message.setText((error.english or "Check the AI service address and model in Settings.")
                            if from_desktop_pet else str(error))
            return
        if not self.store_settings(values):
            message.setText("Could not save settings. Check write access to the data folder."
                            if from_desktop_pet else "本地设置保存失败，请检查数据目录写入权限。")
            return
        self.apply_appearance(values)
        self.refresh_on_open()
        self.goose_status.setText("桌宠设置已保存。")
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        startup_saved = set_startup(self.startup.isChecked())
        if from_desktop_pet:
            if not startup_saved:
                self.message.setText("设置已保存，但开机自启快捷方式更新失败。")
        else:
            self.message.setText("设置已保存。" if startup_saved else "设置已保存，但开机自启快捷方式更新失败。")
        return True


class AnalysisDialog(QDialog):
    """Preview the diagnostic summary before sending it to the selected provider."""

    def __init__(self, parent, config, report, recovery, account=None, on_points=None):
        super().__init__(parent)
        self.setWindowTitle("EveTech · AI 辅助分析")
        self.resize(660, 680)
        self.config = config
        self.report = report
        self.recovery = recovery
        self.account = account if account is not None else cloud.Account()
        self.on_points = on_points
        self.busy = False
        self.kind = getattr(report, "kind", "check")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)

        layout.addWidget(label("分析通道", "strong"))
        self.channel = GlassComboBox()
        if config.is_ollama and config.model:
            self.channel.addItem(f"本机 Ollama · {config.model}", "ollama")
        if self.account.signed_in:
            cost = cloud.cost_of(self.account, self.kind)
            self.channel.addItem("EveTech 云端 · 本次 %d 积分（现有 %d 积分）"
                                 % (cost, self.account.points), "cloud")
        if not config.is_ollama and config.url and config.model:
            self.channel.addItem("自己的 API · %s（不扣积分）" % config.model, "key")
        if self.channel.count() == 0:
            self.channel.addItem("尚未配置 AI 服务", "")
            self.channel.setEnabled(False)
        self.channel.currentIndexChanged.connect(self.paint_endpoint)
        layout.addWidget(self.channel)
        self.endpoint = label("", "muted")
        layout.addWidget(self.endpoint)

        layout.addWidget(label("补充已执行的排障操作", "heading"))
        self.action = GlassComboBox()
        for key, title in FEEDBACK.items():
            self.action.addItem(title, key)
        self.action.currentIndexChanged.connect(self.update_preview)
        layout.addWidget(self.action)
        layout.addWidget(label("即将发送的检测摘要", "strong"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(190)
        layout.addWidget(self.preview)
        self.paint_endpoint()
        self.update_preview()
        row = horizontal()
        self.send = button("确认发送并分析", self.request, "primary")
        row.addWidget(self.send)
        row.addWidget(button("关闭", self.close))
        row.addStretch()
        layout.addLayout(row)
        self.message = label("AI 输出是排障建议，请结合本机复测判断。", "muted")
        layout.addWidget(self.message)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)

    def paint_endpoint(self, _index=None):
        kind = self.channel.currentData()
        if kind == "cloud":
            self.endpoint.setText("发送至 %s · 由云端统一调用模型，本机不需要 API 密钥"
                                  % self.account.base)
        elif kind == "key":
            self.endpoint.setText("发送至 %s" % self.config.url)
        elif kind == "ollama":
            self.endpoint.setText(f"由这台电脑上的 Ollama 分析 · {ollama_base(self.config.url)}")
        else:
            self.endpoint.setText("请先到「设置 → AI 服务」选择 Ollama 或填写 API 配置。")

    def update_preview(self, _index=None):
        self.data = evidence(self.report, self.recovery, self.action.currentData())
        self.preview.setPlainText(json.dumps(self.data, ensure_ascii=False, indent=2))

    def set_busy(self, busy):
        self.busy = busy
        self.send.setEnabled(not busy)
        self.action.setEnabled(not busy)
        self.channel.setEnabled(not busy and self.channel.count() > 1)

    def request(self):
        channel = self.channel.currentData()
        if channel == "cloud":
            self.request_cloud()
        elif channel in ("key", "ollama"):
            self.request_model()
        else:
            self.message.setText("请先到「设置 → AI 服务」配置分析模型。")

    def request_cloud(self):
        self.set_busy(True)
        self.message.setText("正在请求云端分析（会扣除积分）…")
        self.output.clear()
        account, data, kind = self.account, self.data, self.kind

        def operation():
            try:
                return True, cloud.diagnose(account, kind, data)
            except cloud.CloudError as error:
                return False, str(error)

        run_job(operation, self.cloud_finished, self.failed)

    def request_model(self):
        self.set_busy(True)
        self.message.setText("Ollama 正在本机分析，首次加载可能需要一些时间…" if self.config.is_ollama
                             else "正在请求辅助分析…")
        self.output.clear()
        config, data = self.config, self.data

        def operation():
            try:
                return True, analyze(config, data)
            except AIError as error:
                return False, str(error)

        run_job(operation, self.model_finished, self.failed)

    def cloud_finished(self, response):
        self.set_busy(False)
        good, result = response
        if not good:
            self.message.setText(result)
            return
        if self.on_points:
            self.on_points(self.account.points)
        cost = int(result.get("cost") or 0)
        self.message.setText("已扣除 %d 积分，剩余 %d 积分。请返回诊断页面复测并记录恢复结果。"
                             % (cost, self.account.points))
        self.output.setPlainText(cloud.advice_text(result))
        self.channel.setItemText(self.channel.findData("cloud"),
                                 "EveTech 云端 · 本次 %d 积分（现有 %d 积分）"
                                 % (cloud.cost_of(self.account, self.kind), self.account.points))

    def model_finished(self, response):
        self.set_busy(False)
        good, message = response
        self.message.setText("请返回诊断页面复测并记录恢复结果。" if good else message)
        if good:
            self.output.setPlainText(message)

    def failed(self, _error):
        self.set_busy(False)
        self.message.setText("AI 请求失败，请稍后重试。")

    def reject(self):
        if not self.busy:
            super().reject()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)
