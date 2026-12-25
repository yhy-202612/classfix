import json
import os
import sys

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QScrollArea,
                               QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from .. import VERSION
from .. import ai_credentials
from .. import ai_profiles
from .. import cloud
from .. import delta
from ..deepseek_shortcut import is_shortcut, resolve_shortcut
from ..providers import PRESETS, DEEPSEEK_MODEL, DEEPSEEK_URL, LOCAL_HOSTS, api_address, api_endpoint, preset_for
from urllib.parse import urlsplit
from ..ai import (AIConfig, AIError, FEEDBACK, OLLAMA_URL, analyze, available_models,
                  evidence, ollama_base, ollama_models, validate_config)
from ..pptx import find_ffprobe
from ..startup import set_startup, startup_enabled
from ..update import (UpdateError, download, fetch_manifest, install_root, last_update_failure,
                      launch_updater, local_package_info, local_packages, stage, stage_patch,
                      update_cache_directory)
from .ai_service import AIProfilesPanel
from .glass import GlassComboBox, GlassNavigation, GlassSwitch, SlidingStack
from .jobs import run_job
from .overlay import POPUP_SECONDS_RANGE, popup_seconds
from .theme import THEMES, apply_theme
from .theme_option import ThemeOption
from .theme_transition import ThemeTransition
from .web_controls import load_settings_controls
from .widgets import button, horizontal, label, panel, rule
from .window import enable_touch_scroll


SECTIONS = (("appearance", "外观"), ("monitor", "后台监视"),
            ("ai", "AI 服务"), ("updates", "更新"))


class SettingsPage(QWidget):
    scrolls_internally = True

    def __init__(self, app, settings, save, location, on_runtime_changed=None,
                 open_module=None, credential_vault=None):
        super().__init__()
        self.setObjectName("Page")
        self.location = str(location)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        native = QWidget()
        outer.addWidget(native)
        layout = QVBoxLayout(native)
        layout.setContentsMargins(30, 24, 30, 18)
        layout.setSpacing(16)
        titlebar = horizontal(12)
        titlebar.addWidget(label("设置", "title", wrap=False))
        titlebar.addStretch()
        self.message = label("", "muted")
        titlebar.addWidget(self.message)
        titlebar.addWidget(button("保存设置", self.save))
        layout.addLayout(titlebar)
        self.app = app
        self.values = settings
        self.save_values = save
        self.on_runtime_changed = on_runtime_changed
        self.open_module = open_module or (lambda _key: None)
        self.theme_transition = None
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
        duration_row = horizontal(12)
        duration_row.addWidget(label("报错弹窗停留时间", "strong"))
        self.popup_seconds = QSpinBox()
        self.popup_seconds.setAccessibleName("报错弹窗停留时间")
        self.popup_seconds.setRange(*POPUP_SECONDS_RANGE)
        self.popup_seconds.setSuffix(" 秒")
        self.popup_seconds.setValue(popup_seconds(settings))
        duration_row.addWidget(self.popup_seconds)
        duration_row.addStretch()
        content.addLayout(duration_row)
        content.addWidget(label("后台监视也会检查课件打开失败的报错。鼠标移入报错弹窗可暂停计时。", "muted"))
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

        self.ai_panel, content = panel()
        content.addWidget(label("AI 服务", "heading"))
        content.addWidget(label("填入各提供商的 API 密钥即可使用其模型。密钥会使用 Windows 数据保护保存在本机。", "muted"))
        self.ai_provider = GlassComboBox()
        self.ai_provider.setAccessibleName("AI 服务")
        url = settings.get("ai_url", "").strip()
        model = settings.get("ai_model", "").strip()
        if not url and not model:
            url, model = DEEPSEEK_URL, DEEPSEEK_MODEL
        for code, (name, _, _) in PRESETS.items():
            self.ai_provider.addItem(name, code)
        selected = "ollama" if settings.get("ai_provider") == "ollama" else preset_for(url)
        self.ai_provider.setCurrentIndex(self.ai_provider.findData(selected))
        self._environment_url = url
        content.addWidget(self.ai_provider)

        self.api_fields = QWidget()
        api = QVBoxLayout(self.api_fields)
        api.setContentsMargins(0, 0, 0, 0)
        self.url = self.field(api, "API 地址", url, "https://服务地址/v1/chat/completions")
        self.model = self.field(api, "模型名称", model, "服务提供的模型标识")
        self.secret = self.field(api, "API 密钥", "", "输入 API 密钥，专用版可直接输入六位快捷码")
        self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.url.textEdited.connect(lambda _text: self.secret.clear())
        self.token = ""
        self._token_url = ""
        api.addWidget(label("支持 Chat Completions、Responses 和 Messages。换地址请重新填写密钥。", "muted"))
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
        self.ai_provider.currentIndexChanged.connect(self.select_ai_provider)
        self.show_ai_provider()
        self.ai_catalog = ai_profiles.catalog()
        self.ai_keys = {}
        self.ai_saved_ids = set()
        self.ai_vault = (credential_vault if credential_vault is not None
                         else ai_credentials.CredentialVault(self.location))
        self._ai_key_store_error = ""
        try:
            stored_keys = self.ai_vault.load()
        except ai_credentials.CredentialError as error:
            stored_keys = {}
            self._ai_key_store_error = str(error)
        else:
            if self.ai_vault.load_errors:
                self._ai_key_store_error = (f"有 {len(self.ai_vault.load_errors)} 个已保存的 API 密钥无法读取，"
                                            "请在对应提供商中重新填写。")
        self.ai_keys.update(stored_keys)
        self.ai_saved_ids.update(stored_keys)
        self._ai_profile_error = ""
        try:
            self.ai_profiles, self.ai_active = ai_profiles.load(self.values)
        except ai_profiles.ProfileError as error:
            self.ai_profiles, self.ai_active = ai_profiles.migrate_legacy(self.values)
            self._ai_profile_error = str(error)
        self.ai_profiles_mode = "ai_profiles" in self.values and not self._ai_profile_error
        self._ai_service_ui = None

        row = horizontal()
        self._ai_save_button = button("保存 AI 设置", self.save_ai, "primary")
        row.addWidget(self._ai_save_button)
        self.ai_status = label("", "muted")
        row.addWidget(self.ai_status, 1)
        content.addLayout(row)
        self._legacy_ai_widgets = (self.ai_provider, self.api_fields, self.ollama_fields,
                                   self._ai_save_button, self.ai_status)
        self._ai_service_ui = AIProfilesPanel(self)
        content.addWidget(self._ai_service_ui)
        for widget in self._legacy_ai_widgets:
            widget.setVisible(False)
        initial_errors = [message for message in (self._ai_profile_error, self._ai_key_store_error) if message]
        if initial_errors:
            self.ai_status.setText("\n".join(initial_errors))

        appearance, content = panel(22, 16)
        heading = horizontal(8)
        heading.addWidget(label("主题配色", "heading"), 1)
        self.appearance_examples = button("交互效果示例 ↗", self.open_examples, "link")
        heading.addWidget(self.appearance_examples)
        content.addLayout(heading)
        # Keep one value model for both front ends. The native view exposes
        # checkable swatches instead of another popup near the screen edge.
        self.theme = GlassComboBox(self)
        self.theme.hide()
        self.theme_choices = QButtonGroup(self)
        previews = horizontal(12)
        for index, (key, (name, colors)) in enumerate(THEMES.items()):
            self.theme.addItem(name, key)
            option = ThemeOption(name, colors)
            self.theme_choices.addButton(option, index)
            previews.addWidget(option, 1)
        self.theme_choices.idClicked.connect(self.theme.setCurrentIndex)
        self.theme.currentIndexChanged.connect(self.select_theme_option)
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.get("theme", "light"))))
        self.select_theme_option(self.theme.currentIndex())
        self.theme.setAccessibleName("配色")
        content.addLayout(previews)
        content.addWidget(rule())
        self.material = GlassComboBox()
        self.material.addItem("液态玻璃", "glass")
        self.material.addItem("经典", "classic")
        self.material.setCurrentIndex(1 if settings.get("ui_material") == "classic" else 0)
        self.material.setAccessibleName("外观样式")
        self.material.setMinimumWidth(164)
        footer = horizontal(12)
        footer.addWidget(label("控件样式", "strong", wrap=False))
        footer.addWidget(self.material)
        self.appearance_status = label("", "muted")
        footer.addWidget(self.appearance_status, 1)
        self.material.currentIndexChanged.connect(self.appearance_status.clear)
        self.theme.currentIndexChanged.connect(self.appearance_status.clear)
        self.appearance_apply = button("应用外观", self.save_appearance, "primary")
        footer.addWidget(self.appearance_apply)
        content.addLayout(footer)

        data_panel, data = panel(22, 8)
        data_row = horizontal()
        details = QVBoxLayout()
        details.setSpacing(6)
        details.addWidget(label("诊断记录位置", "strong"))
        path = label(str(location), "muted")
        path.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details.addWidget(path)
        data_row.addLayout(details, 1)
        data_row.addWidget(button("复制路径", lambda: QApplication.clipboard().setText(self.location)))
        data.addLayout(data_row)

        self.pending = None
        self.progress = {"done": 0, "total": 0}
        self.ticker = QTimer(self)
        self.ticker.setInterval(400)
        self.ticker.timeout.connect(self.paint_progress)
        updates = self.update_panel(settings)

        self.native_sections = QFrame()
        self.native_sections.setObjectName("SegmentBar")
        self.native_sections.setProperty("sections", True)
        shortcuts = QHBoxLayout(self.native_sections)
        shortcuts.setContentsMargins(4, 4, 4, 4)
        shortcuts.setSpacing(1)
        group = QButtonGroup(self.native_sections)
        self.lens = GlassNavigation(self.native_sections)
        self.active_section = "appearance"
        self.buttons = {}
        self.section_widgets = {}
        self.sections = SlidingStack()
        panels = {"appearance": (appearance, data_panel), "monitor": (background, media),
                  "ai": (self.ai_panel,), "updates": (updates,)}
        for key, title in SECTIONS:
            item = button(title, lambda _checked=False, target=key: self.open_section(target), "segment")
            item.setCheckable(key in panels)
            item.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            group.addButton(item)
            shortcuts.addWidget(item, 1)
            self.buttons[key] = item
            if key not in panels:
                continue
            area = QScrollArea()
            area.setWidgetResizable(True)
            enable_touch_scroll(area)
            section = QWidget()
            section.setObjectName("Page")
            body = QVBoxLayout(section)
            body.setContentsMargins(0, 3, 6, 10)
            body.setSpacing(12)
            for block in panels[key]:
                body.addWidget(block)
            body.addStretch()
            area.setWidget(section)
            self.section_widgets[key] = area
            self.sections.addWidget(area)
        self.buttons["appearance"].setChecked(True)
        self.lens.select(self.buttons["appearance"])
        layout.addWidget(self.native_sections)
        layout.addWidget(self.sections, 1)
        self.controls_view = self.controls_bridge = None
        self.controls_ready = False
        self.controls_painted = False
        self.controls_start = QTimer(self, singleShot=True)
        self.controls_start.timeout.connect(self.start_controls)
        self.controls_start.start(0)
        self.refresh_on_open()

    def select_theme_option(self, index):
        choice = self.theme_choices.button(index)
        if choice is not None:
            choice.setChecked(True)

    def start_controls(self):
        surfaces = getattr(self.window(), "surfaces", None)
        if surfaces is None:
            return
        if self.values.get("ui_material") == "classic":
            self.release_controls()
            self.sync_controls()
            return
        window = self.window()
        if window is not None and not window.isVisible():
            # Autostart/background launches never show the window. Construct the
            # native controllers, but do not keep a hidden WebView2 renderer
            # resident until the window is opened from the tray.
            if not getattr(self, "_window_show_filter", False):
                window.installEventFilter(self)
                self._window_show_filter = True
            return
        if self.controls_view is None:
            self.controls_ready = False
            self.controls_painted = False
            self.controls_view, self.controls_bridge = load_settings_controls(
                surfaces, install_root() / "examples" / "controls.html", self,
            )
            if self.controls_view is not None:
                surfaces.addWidget(self.controls_view)
                bridge = self.controls_bridge
                bridge.available.connect(self.controls_available)
                bridge.section_requested.connect(self.open_section)
                bridge.monitoring_changed.connect(self.set_monitoring)
                bridge.examples_requested.connect(self.open_examples)
                bridge.update_requested.connect(self.check_web_update)
                self.controls_view.renderProcessTerminated.connect(self.controls_terminated)
                if getattr(bridge, "ready_seen", False):
                    self.controls_available()
        self.sync_controls()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Show and watched is self.window():
            QTimer.singleShot(0, self.start_controls)
        return super().eventFilter(watched, event)

    def release_controls(self):
        """Free the WebView2 runtime after switching back to the native UI."""
        view = self.controls_view
        if view is not None:
            surfaces = getattr(self.window(), "surfaces", None)
            if surfaces is not None:
                surfaces.removeWidget(view)
                surfaces.setCurrentIndex(0)
            stop = getattr(view, "stop", None)
            if callable(stop):
                stop()
            view.deleteLater()
        self.controls_view = self.controls_bridge = None
        self.controls_ready = False
        self.controls_painted = False

    def controls_available(self):
        self.controls_ready = True
        self.controls_bridge.watch()
        self.sync_controls()

    def controls_terminated(self, _status, _code):
        self.controls_ready = False
        self.controls_painted = False
        self.sync_controls()

    def using_web(self):
        return self.controls_ready and self.values.get("ui_material") != "classic"

    def select_surface(self):
        # Keep network content out of the local workbench and its JS bridge.
        # The bridge announces readiness before React has painted the first
        # frame; keep the native page visible until that frame is on screen so
        # a cold WebView2/WebGL start never exposes a blank window.
        window = self.window()
        if self.using_web() and self.controls_painted and window.current_key != "transfer":
            window.surfaces.setCurrentWidget(self.controls_view)
        else:
            window.surfaces.setCurrentIndex(0)

    def sync_controls(self):
        if self.using_web():
            self.controls_view.page().setBackgroundColor(self.app.palette().window().color())
            self.controls_bridge.publish()
            if not self.controls_painted:
                self.show_native(self.active_section if self.active_section in self.section_widgets else "appearance")
            self.select_surface()
        else:
            if self.controls_bridge is not None and hasattr(self.controls_bridge, "rescan"):
                self.controls_bridge.rescan.stop()
            if self.controls_view is not None:
                self.window().surfaces.setCurrentIndex(0)
            self.show_native(self.active_section if self.active_section in self.section_widgets else "appearance")

    def show_native(self, key):
        target = self.section_widgets[key]
        direction = 1 if self.sections.indexOf(target) > self.sections.currentIndex() else -1
        self.sections.present(target, direction)
        self.buttons[key].setChecked(True)
        self.lens.select(self.buttons[key])

    def open_section(self, key):
        if key in ("goose", "wallpaper"):
            self.open_module(key)
            return
        if key not in self.section_widgets:
            return
        self.active_section = key
        self.sync_controls()

    def warm_sweep(self):
        if self.theme_transition is None and self.using_web():
            self.theme_transition = ThemeTransition(self.window(), install_root() / "examples" / "sweep.html")
        if self.theme_transition is not None:
            self.theme_transition.prepare()

    def set_monitoring(self, enabled):
        values = {"monitor_enabled": "1" if enabled else "0"}
        if self.save_values(values):
            self.values.update(values)
            self.monitor.setChecked(enabled)
            if self.on_runtime_changed:
                self.on_runtime_changed(values)
        self.sync_controls()

    def save_web_monitoring(self, threshold, etw, memory, path=None, startup=None, seconds=None):
        if not self.threshold.minimum() <= threshold <= self.threshold.maximum():
            return False
        values = {"low_volume_threshold": str(threshold), "media_etw": "1" if etw else "0",
                  "memory_alerts": "1" if memory else "0"}
        if seconds is not None:
            if type(seconds) is not int or not self.popup_seconds.minimum() <= seconds <= self.popup_seconds.maximum():
                return False
            values["error_popup_seconds"] = str(seconds)
        if path is not None:
            path = path.strip()
            if path and not find_ffprobe(path):
                self.detected.setText("找不到指定的 FFprobe，请检查路径。")
                return False
            values["ffprobe"] = path
        if not self.save_values(values):
            return False
        self.values.update(values)
        if path is not None:
            self.path.setText(path)
            self.refresh_on_open()
        if startup is not None and startup != self.startup.isChecked():
            if set_startup(startup):
                self.startup.setChecked(startup)
            else:
                self.detected.setText("监视设置已保存，但开机自启更新失败。")
        self.threshold.setValue(threshold)
        if seconds is not None:
            self.popup_seconds.setValue(seconds)
        self.media_etw.setChecked(etw)
        self.memory_alerts.setChecked(memory)
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        self.sync_controls()
        return startup is None or startup == self.startup.isChecked()

    def apply_web_appearance(self, theme, material, x, y):
        theme_index = self.theme.findData(theme)
        material_index = self.material.findData(material)
        if theme_index < 0 or material_index < 0:
            return False
        if self.theme_transition is not None and self.theme_transition.active:
            return False
        self.theme.setCurrentIndex(theme_index)
        self.material.setCurrentIndex(material_index)
        origin = self.controls_view.mapToGlobal(QPoint(x, y))
        return self.save_appearance(sweep_origin=origin)

    def check_web_update(self):
        self.open_section("updates")
        if self.pending is None and self.update_button.isEnabled():
            self.check_update()

    def open_examples(self):
        index = install_root() / "examples" / "index.html"
        if not index.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(index))):
            QMessageBox.warning(self, "交互效果示例", "无法打开示例。请检查完整发布包的 examples 文件夹。")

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
        self.update_progress = QProgressBar()
        self.update_progress.setAccessibleName("软件更新下载进度")
        self.update_progress.setTextVisible(False)
        self.update_progress.hide()
        content.addWidget(self.update_progress)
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
            self.update_progress.hide()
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

    def start_download(self, manifest, force_full=False, plan=None, fallback_reason=""):
        if not force_full:
            self.used_fallback = False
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
        if fallback_reason:
            self.download_prefix = "%s 已改为下载完整包，正在下载…" % fallback_reason
        elif plan["mode"] == "patch":
            self.download_prefix = "正在下载增量更新…"
        else:
            self.download_prefix = "正在下载…"
        if plan["mode"] == "patch":
            name = "EveTech-%s-to-%s.patch.zip" % (plan["entry"].get("from") or "old", manifest["version"])
            self.progress.update(done=0, total=entry["size"])
            self.ticker.start()
            self.busy(True, self.download_prefix)
        else:
            name = "EveTech-%s-Windows-x64.zip" % manifest["version"]
            self.progress.update(done=0, total=entry["size"])
            self.ticker.start()
            self.busy(True, self.download_prefix)
        total = max(0, int(entry.get("size") or 0))
        self.update_progress.setRange(0, total)
        self.update_progress.setValue(0)
        self.update_progress.show()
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
        prefix = getattr(self, "download_prefix", "正在下载…")
        if total:
            self.update_progress.setRange(0, total)
            self.update_progress.setValue(min(done, total))
            self.update_status.setText("%s %d%% · %.1f / %.1f MB"
                                       % (prefix, min(100, done * 100 // total),
                                          done / 1048576.0, total / 1048576.0))
        else:
            self.update_progress.setRange(0, 0)
            self.update_status.setText("%s %.1f MB" % (prefix, done / 1048576.0))

    def download_ready(self, manifest, plan, result):
        self.ticker.stop()
        self.busy(False)
        if isinstance(result, dict) and "error" in result:
            if plan.get("mode") == "patch":
                self.used_fallback = True
                self.start_download(manifest, force_full=True, fallback_reason=str(result["error"]))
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
                self.start_download(manifest, force_full=True, fallback_reason=str(result["error"]))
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
            return True
        return False

    def config(self):
        if self.ai_profiles_mode:
            profile = ai_profiles.current_profile(self.ai_profiles, self.ai_active)
            model = ai_profiles.current_model(profile, self.ai_active)
            if profile is None or model is None:
                return AIConfig("", "")
            token, _source = self._ai_key(profile)
            try:
                return ai_profiles.active_config(profile, model, token)
            except ai_profiles.ProfileError:
                return AIConfig("", "")
        url = self.values.get("ai_url", "")
        token = self.token if url == self._token_url else ""
        if not token and url == self._environment_url:
            token = os.environ.get("EVETECH_AI_KEY") or os.environ.get("CLASSFIX_AI_KEY", "")
        return AIConfig.from_settings(self.values, token)

    def _ai_profile(self, profile_id):
        for profile in self.ai_profiles:
            if profile["id"] == profile_id:
                return profile
        return None

    def _ai_env_key(self, profile):
        if profile.get("origin") != "deepseek":
            return ""
        try:
            endpoint = api_endpoint(profile.get("url", ""), profile.get("protocol", "openai-chat"))
        except ValueError:
            return ""
        url = urlsplit(endpoint)
        if (url.scheme != "https" or url.netloc.lower() != "api.deepseek.com"
                or url.path not in ("/chat/completions", "/v1/chat/completions")):
            return ""
        return os.environ.get("EVETECH_AI_KEY") or os.environ.get("CLASSFIX_AI_KEY", "")

    def _ai_key(self, profile):
        if not profile:
            return "", ""
        key = self.ai_keys.get(profile["id"], "")
        if key:
            return key, ("saved" if profile["id"] in self.ai_saved_ids else "session")
        key = self._ai_env_key(profile)
        return key, ("env" if key else "")

    def _ai_public_profiles(self):
        result = []
        for profile in self.ai_profiles:
            item = ai_profiles.public_profile(profile)
            key, source = self._ai_key(profile)
            item["protocol_label"] = ai_profiles.protocol_label(profile.get("protocol", ""))
            item["retry_label"] = ai_profiles.retry_label(profile.get("retry", "transient"))
            item["needs_key"] = ai_profiles.needs_key(profile)
            item["has_key"] = bool(key)
            item["key_hint"] = ai_profiles.mask_key(key)
            item["key_source"] = source
            item["key_saved"] = profile["id"] in self.ai_saved_ids
            item["ready"] = not item["needs_key"] or bool(key)
            result.append(item)
        return result

    def _ai_catalog_public(self):
        catalog = []
        for template in self.ai_catalog:
            item = ai_profiles.public_profile(template)
            item["protocol_label"] = ai_profiles.protocol_label(template.get("protocol", ""))
            item["retry_label"] = ai_profiles.retry_label(template.get("retry", "transient"))
            catalog.append(item)
        return catalog

    def ai_public_state(self):
        return {
            "providers": self._ai_public_profiles(),
            "current": dict(self.ai_active),
            "catalog": self._ai_catalog_public(),
            "protocols": [{"value": protocol, "label": ai_profiles.protocol_label(protocol)}
                          for protocol in ("openai-chat", "openai-responses",
                                           "anthropic-messages", "ollama")],
            "retries": [{"value": value, "label": label} for value, label in ai_profiles.RETRY_POLICIES],
            "input_types": [{"value": value, "label": label} for value, label in ai_profiles.INPUT_TYPES],
            "thinking_levels": list(ai_profiles.THINKING_LEVELS),
            "account": {"name": "EveTech 账号", "signedIn": bool(self.values.get("cloud_token"))},
            "error": "\n".join(message for message in (self._ai_profile_error, self._ai_key_store_error)
                               if message),
        }

    def ai_select_model(self, provider_id, model_id):
        profile = self._ai_profile(provider_id)
        if profile is None:
            self.ai_status.setText("找不到所选提供商。")
            return False
        if not any(model["id"] == model_id for model in profile["models"]):
            self.ai_status.setText("找不到所选模型。")
            return False
        if not self._ai_commit(self.ai_profiles, {"provider": provider_id, "model": model_id}, "当前模型已切换。"):
            return False
        return True

    def _ai_commit(self, profiles, active, message=""):
        active = ai_profiles.resolve_active(profiles, active)
        profile = ai_profiles.current_profile(profiles, active)
        model = ai_profiles.current_model(profile, active)
        patch = ai_profiles.save_patch(profiles, active)
        legacy = ai_profiles.legacy_values(profile, model) if profile is not None else {
            "ai_provider": "api", "ai_url": "", "ai_model": "", "ollama_model": ""}
        patch.update(legacy)
        if not self.save_values(patch):
            self.ai_status.setText("无法保存模型配置，请检查数据目录的写入权限。")
            return False
        self.values.update(patch)
        self.ai_profiles = profiles
        self.ai_active = active
        self.ai_profiles_mode = True
        self._ai_validate_refresh()
        self._ai_sync_legacy_widgets()
        if message:
            self.ai_status.setText(message)
        if self.on_runtime_changed:
            self.on_runtime_changed(patch)
        self._ai_notify()
        return True

    def _ai_validate_refresh(self):
        if not self.ai_profiles:
            self.ai_active = {"provider": "", "model": ""}
            return
        self.ai_active = ai_profiles.resolve_active(self.ai_profiles, self.ai_active)

    def _ai_sync_legacy_widgets(self):
        profile = ai_profiles.current_profile(self.ai_profiles, self.ai_active)
        model = ai_profiles.current_model(profile, self.ai_active)
        widgets = [self.ai_provider, self.url, self.model, self.ollama_url, self.ollama_model]
        for widget in widgets:
            widget.blockSignals(True)
        try:
            if profile is None:
                self.ai_provider.setCurrentIndex(max(self.ai_provider.findData("api"), 0))
                self.url.clear()
                self.model.clear()
                return
            if profile.get("protocol") == "ollama":
                self.ai_provider.setCurrentIndex(self.ai_provider.findData("ollama"))
                self.ollama_url.setText(profile.get("url", OLLAMA_URL))
                self.ollama_model.clear()
                if model:
                    self.ollama_model.addItem(model["id"], model["id"])
                    self.ollama_model.setCurrentIndex(0)
                return
            code = profile.get("origin") if profile.get("origin") in PRESETS else "api"
            if code == "ollama":
                code = "api"
            self.ai_provider.setCurrentIndex(max(self.ai_provider.findData(code), 0))
            try:
                endpoint = api_endpoint(profile.get("url", ""), profile.get("protocol", "openai-chat"))
            except ValueError:
                endpoint = profile.get("url", "")
            self.url.setText(endpoint)
            self.model.setText(model["id"] if model else "")
            if self.ollama_url.text().strip() == "":
                self.ollama_url.setText(OLLAMA_URL)
        finally:
            for widget in widgets:
                widget.blockSignals(False)

    def _ai_notify(self):
        ui = self._ai_service_ui
        if ui is not None:
            QTimer.singleShot(0, ui.refresh)
        bridge = getattr(self, "controls_bridge", None)
        if bridge is not None:
            bridge.schedule()

    def _ai_resolve_secret(self, profile, secret):
        secret = (secret or "").strip()
        if not secret:
            return ""
        endpoint = profile.get("url", "")
        if profile.get("protocol") != "ollama":
            try:
                endpoint = api_endpoint(endpoint, profile.get("protocol", "openai-chat"))
            except ValueError:
                pass
        provider = profile.get("origin") if profile.get("origin") == "deepseek" else "api"
        if is_shortcut(secret):
            secret = resolve_shortcut(provider, endpoint, secret)
        if any(ord(c) < 33 or ord(c) > 126 for c in secret):
            raise AIError("密钥中含空格或不可用字符，请重新粘贴。")
        return secret

    def ai_save_provider(self, profile_id, data, secret, clear_key=False):
        if not isinstance(data, dict):
            self.ai_status.setText("提供商配置格式不正确。")
            return False
        raw = dict(data)
        origin = raw.get("origin")
        if origin not in ai_profiles.template_ids() and origin != "custom":
            raw["origin"] = "custom"
        incoming = ai_profiles.normalise_profile(raw)
        if incoming is None:
            self.ai_status.setText("提供商配置格式不正确。")
            return False
        existing = self._ai_profile(profile_id) if profile_id else None
        if profile_id and existing is None:
            self.ai_status.setText("找不到要编辑的提供商。")
            return False
        if existing is not None:
            incoming["id"] = existing["id"]
            incoming["origin"] = existing.get("origin", incoming.get("origin", "custom"))
        else:
            origin = incoming.get("origin")
            if origin in ai_profiles.template_ids() and any(p.get("origin") == origin for p in self.ai_profiles):
                incoming["id"] = ai_profiles.new_id(origin)
            elif any(p["id"] == incoming["id"] for p in self.ai_profiles):
                incoming["id"] = ai_profiles.new_id("custom")
        try:
            ai_profiles.validate_profile(incoming)
            key = self._ai_resolve_secret(incoming, secret)
        except (ai_profiles.ProfileError, AIError) as error:
            self.ai_status.setText(str(error))
            return False
        old_url = ""
        if existing is not None:
            try:
                old_url = (ollama_base(existing["url"]) if existing.get("protocol") == "ollama"
                           else api_endpoint(existing["url"], existing.get("protocol", "openai-chat")))
            except Exception:
                old_url = existing.get("url", "")
        new_url = ""
        try:
            new_url = (ollama_base(incoming["url"]) if incoming.get("protocol") == "ollama"
                       else api_endpoint(incoming["url"], incoming.get("protocol", "openai-chat")))
        except Exception:
            new_url = incoming.get("url", "")
        target_id = incoming["id"]
        old_key = self.ai_keys.get(target_id, "")
        old_saved = target_id in self.ai_saved_ids
        endpoint_changed = existing is not None and old_url != new_url
        shortcut_input = bool(key and is_shortcut((secret or "").strip()))
        if key:
            action = "session" if shortcut_input else "set"
        elif existing is not None and (clear_key or endpoint_changed) and (old_key or old_saved):
            action = "delete"
        else:
            action = "keep"
        try:
            if action == "set":
                self.ai_vault.set(target_id, key)
            elif action == "delete":
                self.ai_vault.delete(target_id)
            elif action == "session" and old_saved:
                self.ai_vault.delete(target_id)
        except ai_credentials.CredentialError as error:
            self.ai_status.setText(str(error))
            return False
        if action == "set":
            self.ai_keys[target_id] = key
            self.ai_saved_ids.add(target_id)
        elif action == "delete":
            self.ai_keys.pop(target_id, None)
            self.ai_saved_ids.discard(target_id)
        elif action == "session":
            self.ai_keys[target_id] = key
            self.ai_saved_ids.discard(target_id)
        profiles = [incoming if p["id"] == target_id else p for p in self.ai_profiles]
        if existing is None:
            profiles.append(incoming)
        active = {"provider": target_id, "model": self.ai_active.get("model", "")} \
            if existing is None and not any(p.get("models") for p in self.ai_profiles) \
            else dict(self.ai_active)
        if existing is not None and self.ai_active.get("provider") == existing["id"]:
            active = {"provider": target_id, "model": self.ai_active.get("model", "")}
        success = self._ai_commit(profiles, active, f"已保存提供商「{incoming['name']}」。")
        if not success:
            try:
                if action == "set":
                    if old_saved:
                        self.ai_vault.set(target_id, old_key)
                    else:
                        self.ai_vault.delete(target_id)
                elif (action == "delete" or action == "session") and old_saved:
                    self.ai_vault.set(target_id, old_key)
            except ai_credentials.CredentialError:
                pass
            if old_key:
                self.ai_keys[target_id] = old_key
            else:
                self.ai_keys.pop(target_id, None)
            if old_saved:
                self.ai_saved_ids.add(target_id)
            else:
                self.ai_saved_ids.discard(target_id)
            return False
        if action == "set":
            self.ai_status.setText("提供商已保存；API 密钥已保存到本机。")
        elif action == "session":
            self.ai_status.setText("提供商已保存；快捷码解锁的密钥仅在本次运行有效。")
        elif action == "delete":
            self.ai_status.setText("提供商已保存；已清除已保存的 API 密钥。")
        return success

    def ai_delete_provider(self, profile_id):
        if self._ai_profile(profile_id) is None:
            self.ai_status.setText("找不到要删除的提供商。")
            return False
        old_key = self.ai_keys.get(profile_id, "")
        old_saved = profile_id in self.ai_saved_ids
        if old_saved:
            try:
                self.ai_vault.delete(profile_id)
            except ai_credentials.CredentialError as error:
                self.ai_status.setText(str(error))
                return False
        self.ai_keys.pop(profile_id, None)
        self.ai_saved_ids.discard(profile_id)
        profiles = [profile for profile in self.ai_profiles if profile["id"] != profile_id]
        success = self._ai_commit(profiles, self.ai_active, "已删除提供商。")
        if not success:
            if old_key:
                self.ai_keys[profile_id] = old_key
            if old_saved:
                self.ai_saved_ids.add(profile_id)
                try:
                    self.ai_vault.set(profile_id, old_key)
                except ai_credentials.CredentialError:
                    pass
            return False
        return success

    def ai_discover_models(self, profile_id, data, secret):
        profile = self._ai_profile(profile_id) if profile_id else None
        raw = data if isinstance(data, dict) else {}
        if profile is not None:
            raw = {**profile, **raw}
        if not isinstance(raw.get("name"), str) or not raw["name"].strip():
            raw["name"] = raw.get("name") or "自定义 API"
        candidate = dict(raw)
        candidate["id"] = profile_id or raw.get("id") or "preview"
        candidate["origin"] = (profile or {}).get("origin", candidate.get("origin", "custom"))
        if candidate["origin"] not in ai_profiles.template_ids() and candidate["origin"] != "custom":
            candidate["origin"] = "custom"
        normalised = ai_profiles.normalise_profile(candidate)
        if normalised is None:
            self.ai_status.setText("API 地址或协议格式不正确。")
            return {"ok": False, "message": "API 地址或协议格式不正确。"}
        try:
            ai_profiles.validate_profile(normalised)
        except ai_profiles.ProfileError as error:
            self.ai_status.setText(str(error))
            return {"ok": False, "message": str(error)}
        old_key, _source = self._ai_key(profile) if profile is not None else ("", "")
        key = ""
        if secret and secret.strip():
            try:
                key = self._ai_resolve_secret(normalised, secret)
            except (ai_profiles.ProfileError, AIError) as error:
                self.ai_status.setText(str(error))
                return {"ok": False, "message": str(error)}
        elif profile is not None:
            try:
                old_endpoint = (ollama_base(profile["url"]) if profile.get("protocol") == "ollama"
                                else api_endpoint(profile["url"], profile.get("protocol", "openai-chat")))
                new_endpoint = (ollama_base(normalised["url"]) if normalised.get("protocol") == "ollama"
                                else api_endpoint(normalised["url"], normalised.get("protocol", "openai-chat")))
            except Exception:
                old_endpoint, new_endpoint = profile.get("url", ""), normalised.get("url", "")
            if old_endpoint == new_endpoint:
                key = old_key
        try:
            protocol = normalised.get("protocol", "openai-chat")
            url = normalised.get("url", "")
            if protocol == "ollama":
                config = AIConfig(url, "", provider="ollama", protocol="ollama")
            else:
                config = AIConfig(url, "", key, protocol=protocol)
            models = available_models(config)
        except AIError as error:
            self.ai_status.setText(str(error))
            return {"ok": False, "message": str(error)}
        self.ai_status.setText(f"找到 {len(models)} 个可用模型。")
        return {"ok": True, "models": models, "message": f"找到 {len(models)} 个可用模型。"}

    def ai_restore_defaults(self, profile_id):
        profile = self._ai_profile(profile_id)
        if profile is None:
            return False
        try:
            ai_profiles.restore_default_models(profile)
        except ai_profiles.ProfileError as error:
            self.ai_status.setText(str(error))
            return False
        return self._ai_commit(self.ai_profiles, self.ai_active, "已恢复默认模型目录。")

    def select_ai_provider(self, _index=None):
        provider = self.ai_provider.currentData()
        self.secret.clear()
        if provider != "ollama":
            _, endpoint, model = PRESETS[provider]
            if provider == "api" and preset_for(self.values.get("ai_url", "")) == "api":
                endpoint, model = self.values.get("ai_url", ""), self.values.get("ai_model", "")
            self.url.setText(endpoint)
            self.model.setText(model)
        self.show_ai_provider()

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
        local = self.ai_provider.currentData() == "ollama"
        values = {"ai_provider": "ollama" if local else "api",
                  "ollama_url": self.ollama_url.text().strip() or OLLAMA_URL,
                  "ollama_model": self.ollama_model.currentData() or ""}
        if not local:
            values.update(ai_url=self.url.text().strip(), ai_model=self.model.text().strip())
        validate_config(AIConfig.from_settings(values, self.secret.text().strip()))
        if not local:
            values["ai_url"] = api_address(values["ai_url"])
        return values

    def store_settings(self, values):
        submitted = self.secret.text().strip()
        if "ai_url" in values:
            submitted = resolve_shortcut(self.ai_provider.currentData(), values["ai_url"],
                                         submitted)
        if not self.save_values(values):
            return False
        self.values.update(values)
        if "ai_url" in values:
            url = values["ai_url"]
            if submitted or url != self._token_url:
                self.token, self._token_url = submitted, url
            self.url.setText(url)
        self.secret.clear()
        return True

    def save_ai(self):
        try:
            values = self.ai_settings_values()
            shortcut = "ai_url" in values and is_shortcut(self.secret.text().strip())
            saved = self.store_settings(values)
        except AIError as error:
            self.ai_status.setText(str(error))
            return
        if not saved:
            self.ai_status.setText("无法保存 AI 设置，请检查数据目录的写入权限。")
            return
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        config = self.config()
        if not config.is_ollama and not config.token and urlsplit(config.url).hostname not in LOCAL_HOSTS:
            self.ai_status.setText("已保存地址和模型。当前没有 API 密钥，如需鉴权请填写后再保存。")
        elif shortcut:
            self.ai_status.setText("已使用 DeepSeek 专用密钥，本次运行有效。")
        else:
            self.ai_status.setText("AI 设置已保存。")
        return True

    def refresh_on_open(self):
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
            material_changed = values["ui_material"] != self.values.get("ui_material", "glass")
            self.values.update(values)
            if changed and sweep_origin is not None and values["ui_material"] == "glass":
                if self.theme_transition is None:
                    self.theme_transition = ThemeTransition(self.window(), install_root() / "examples" / "sweep.html")
                if not self.theme_transition.start(sweep_origin, lambda: self.apply_appearance(values)):
                    self.apply_appearance(values)
            elif changed or material_changed:
                self.apply_appearance(values)
            else:
                self.sync_controls()
            self.appearance_status.setText("外观已保存。")
        else:
            self.appearance_status.setText("无法保存外观，请检查数据目录的写入权限。")
        self.appearance_status.show()
        return saved

    def save(self):
        values = {**self.appearance_values(), "ffprobe": self.path.text().strip(),
                  "monitor_enabled": "1" if self.monitor.isChecked() else "0",
                  "media_etw": "1" if self.media_etw.isChecked() else "0",
                  "memory_alerts": "1" if self.memory_alerts.isChecked() else "0",
                  "low_volume_threshold": str(self.threshold.value()),
                  "error_popup_seconds": str(self.popup_seconds.value()),
                  "update_check": "1" if self.auto_check.isChecked() else "0"}
        if values["ffprobe"] and not find_ffprobe(values["ffprobe"]):
            self.message.setText("找不到指定的 ffprobe.exe，请检查路径。")
            return
        try:
            if self.ai_profiles_mode:
                saved = self.save_values(values)
            else:
                values.update(self.ai_settings_values())
                saved = self.store_settings(values)
        except AIError as error:
            self.message.setText(str(error))
            return
        if saved:
            self.values.update(values)
        if not saved:
            self.message.setText("本地设置保存失败，请检查数据目录写入权限。")
            return
        self.apply_appearance(values)
        self.refresh_on_open()
        if self.on_runtime_changed:
            self.on_runtime_changed(values)
        startup_saved = set_startup(self.startup.isChecked())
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
