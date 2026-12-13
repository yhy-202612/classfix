"""Wallpaper manager: local wallpapers, their hosts, and dependency installation."""

from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QScrollArea, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from .. import wallpaper
from ..startup import startup_enabled
from .glass import GlassSwitch
from .jobs import run_job
from .widgets import button, clear, horizontal, label, panel, rule
from .window import Page



class WallpaperTile(QFrame):
    """Fixed-height image preview and compact metadata/action."""

    def __init__(self, item, parent=None):
        super().__init__(parent)
        self.setObjectName("Panel")
        self.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 8)
        layout.setSpacing(4)
        self.preview = QLabel()
        self.preview.setObjectName("WallpaperPreview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedHeight(82)
        self.preview.setMinimumWidth(48)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        source = item.get("thumbnail")
        pixmap = QPixmap(str(source)) if source else QPixmap()
        if pixmap.isNull():
            self.preview.setText("暂无预览")
            self.preview.setAccessibleName(item["name"] + "，暂无预览")
        else:
            self.preview.setPixmap(pixmap.scaled(300, 169,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(self.preview)
        title = label(item["name"], "strong", wrap=False)
        title.setToolTip(item["name"])
        layout.addWidget(title)
        description = label(item["description"], "small", wrap=False)
        description.setToolTip(item["description"])
        layout.addWidget(description)
        self.apply_button = button("应用", item["apply"], "primary")
        layout.addWidget(self.apply_button)

def busy_buttons(page):
    """Every action that must stay disabled while one wallpaper job runs."""
    widgets = [getattr(page, name, None) for name in
               ("aurora_apply", "lively_open", "bing_open", "pause", "resume")]
    for _state, install, open_button, uninstall in getattr(page, "host_rows", {}).values():
        widgets.extend((install, open_button, uninstall))
    return [widget for widget in widgets if widget is not None]


class WallpaperPage(Page):
    def __init__(self, settings, save_values, open_startup=None):
        super().__init__("壁纸管理", "管理极光天幕、Bing 每日壁纸和本机已有的 Lively 壁纸，"
                                   "也可以在这里安装或卸载壁纸软件。")
        self.values = settings
        self.save_values = save_values
        self.open_startup = open_startup
        self.states = {}
        self.wallpaper_items = []
        self.wallpaper_actions = []
        self.wallpaper_apply_callbacks = []
        self.view_mode = settings.get("wallpaper_view_mode", "details")
        if self.view_mode not in ("details", "preview"):
            self.view_mode = "details"

        card, content = panel()
        row = horizontal(10)
        row.addWidget(label("桌面壁纸", "heading"), 1)
        row.addWidget(button("刷新状态", self.refresh, "link"))
        content.addLayout(row)
        self.summary = label("正在检查 Lively 和 Bing 壁纸…", "muted")
        content.addWidget(self.summary)
        self.wallpaper_status = label("", "muted")
        content.addWidget(self.wallpaper_status)
        self.body.addWidget(card)

        card, content = panel()
        row = horizontal(10)
        row.addWidget(label("我的壁纸", "heading"), 1)
        row.addWidget(label("显示方式", "muted", wrap=False))
        self.details_mode = QToolButton()
        self.details_mode.setText("详细信息")
        self.details_mode.setCheckable(True)
        self.details_mode.setAccessibleName("详细信息模式")
        self.details_mode.setToolTip("以列表显示壁纸名称和来源")
        self.preview_mode = QToolButton()
        self.preview_mode.setText("预览模式")
        self.preview_mode.setCheckable(True)
        self.preview_mode.setAccessibleName("预览模式")
        self.preview_mode.setToolTip("每行五列显示壁纸预览")
        self.mode_group = QWidget()
        mode_row = QHBoxLayout(self.mode_group)
        mode_row.setContentsMargins(0, 0, 0, 0)
        mode_row.setSpacing(2)
        mode_row.addWidget(self.details_mode)
        mode_row.addWidget(self.preview_mode)
        row.addWidget(self.mode_group)
        row.addWidget(button("打开 Lively 库", lambda: self.run_wallpaper(wallpaper.open_lively), "link"))
        row.addWidget(button("添加本地壁纸…", self.add_wallpaper, "link"))
        content.addLayout(row)
        content.addWidget(label("点「应用」把壁纸交给对应软件播放；暂停后桌面保持当前画面。", "muted"))
        # Direct widgets keep this section projectable by the glass workspace.
        self.wallpaper_list = QWidget()
        self.wallpaper_list.setObjectName("WallpaperDetails")
        self.wallpaper_stack = QVBoxLayout(self.wallpaper_list)
        self.wallpaper_stack.setContentsMargins(0, 0, 0, 0)
        self.wallpaper_stack.setSpacing(8)
        content.addWidget(self.wallpaper_list)
        self.grid_container = QWidget()
        self.grid_container.setObjectName("WallpaperPreviewGrid")
        self.grid = QGridLayout(self.grid_container)
        self.grid.setContentsMargins(2, 2, 2, 2)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(8)
        content.addWidget(self.grid_container)
        self.details_mode.clicked.connect(lambda: self.set_view_mode("details"))
        self.preview_mode.clicked.connect(lambda: self.set_view_mode("preview"))
        content.addWidget(rule())
        row = horizontal()
        self.pause = button("暂停动态壁纸", lambda: self.run_wallpaper(
            lambda: wallpaper.set_lively_playback(False)))
        self.resume = button("恢复动态壁纸", lambda: self.run_wallpaper(
            lambda: wallpaper.set_lively_playback(True)))
        row.addWidget(self.pause)
        row.addWidget(self.resume)
        row.addWidget(button("导出极光 ZIP…", self.export_aurora))
        row.addWidget(button("Windows 聚焦设置", self.open_background_settings, "link"))
        row.addStretch()
        content.addLayout(row)
        self.body.addWidget(card)

        card, content = panel()
        content.addWidget(label("壁纸软件", "heading"))
        content.addWidget(label("安装和卸载都会使用 Windows 程序包管理器，并保留系统安装器的确认步骤。", "muted"))
        self.host_rows = {}
        for key in ("lively", "bing"):
            row = horizontal(10)
            name = label(wallpaper.dependency_name(key), "strong")
            state = label("正在检查…", "muted")
            install = button("下载安装", lambda key=key: self.install_host(key), "primary")
            uninstall = button("卸载", lambda key=key: self.uninstall_host(key))
            open_button = button("打开", lambda key=key: self.open_host(key))
            site = button("官网", lambda key=key: QDesktopServices.openUrl(
                QUrl(wallpaper.dependency_site(key))), "link")
            row.addWidget(name)
            row.addWidget(state, 1)
            row.addWidget(install)
            row.addWidget(open_button)
            row.addWidget(uninstall)
            row.addWidget(site)
            content.addLayout(row)
            self.host_rows[key] = (state, install, open_button, uninstall)
        self.bing_at_login = GlassSwitch("EveTech 随 Windows 启动时，同时启动 Bing 壁纸")
        self.bing_at_login.setChecked(settings.get("wallpaper_bing_at_login") == "1")
        content.addWidget(self.bing_at_login)
        self.bing_at_login.toggled.connect(self.save_bing_startup)
        self.body.addWidget(card)

        # Kept for the shared run_wallpaper() flow and older callers.
        self.aurora_apply = button("应用极光", lambda: self.run_wallpaper(wallpaper.apply_aurora), "primary")
        self.lively_open = button("打开 Lively", lambda: self.run_wallpaper(wallpaper.open_lively))
        self.bing_open = button("启动 Bing 壁纸", lambda: self.run_wallpaper(wallpaper.launch_bing))
        self.refresh_wallpapers()
        self.set_view_mode(self.view_mode, persist=False)
        self.refresh()

    # ------------------------------------------------------------------ 状态
    def set_view_mode(self, mode, persist=True):
        if mode not in ("details", "preview"):
            return False
        self.view_mode = mode
        self.details_mode.setChecked(mode == "details")
        self.preview_mode.setChecked(mode == "preview")
        self.wallpaper_list.setVisible(mode == "details")
        self.grid_container.setVisible(mode == "preview")
        if persist and self.values.get("wallpaper_view_mode") != mode:
            if self.save_values({"wallpaper_view_mode": mode}):
                self.values["wallpaper_view_mode"] = mode
        self.content_changed.emit()
        return True

    def refresh(self):
        states = {key: wallpaper.dependency_state(key) for key in ("lively", "bing")}
        self.states = states
        parts = []
        for key, state in states.items():
            parts.append(f"{state['name']} · " + (
                "运行中" if state["running"] else "已安装" if state["installed"] else "未安装"))
        self.summary.setText(" · ".join(parts))
        for key, (state_label, install, open_button, uninstall) in self.host_rows.items():
            state = states[key]
            state_label.setText("运行中" if state["running"] else "已安装" if state["installed"] else "未安装")
            install.setVisible(not state["installed"])
            uninstall.setVisible(state["installed"])
            open_button.setEnabled(state["installed"])
        self.refresh_wallpapers()
        self.content_changed.emit()

    def wallpaper_cards(self):
        cards = [{"name": "极光天幕 2.3", "description": "EveTech 内置 · 由 Lively 播放",
                  "thumbnail": wallpaper.aurora_source() / "thumbnail.jpg",
                  "apply": lambda: self.run_wallpaper(wallpaper.apply_aurora)}]
        bing_preview = getattr(wallpaper, "bing_thumbnail", lambda: None)()
        cards.append({"name": "Bing 每日壁纸", "description": "微软每日图片 · 由 Bing 壁纸更新",
                      "thumbnail": bing_preview,
                      "apply": lambda: self.run_wallpaper(wallpaper.launch_bing)})
        for item in wallpaper.lively_wallpapers():
            cards.append({"name": item["name"],
                          "description": "Lively 壁纸库 · " + (item["type"] or "本机壁纸"),
                          "thumbnail": Path(item["path"]) / "thumbnail.jpg",
                          "apply": lambda path=item["path"]: self.run_wallpaper(
                              lambda: wallpaper.apply_lively_wallpaper(path))})
        return cards

    def refresh_wallpapers(self):
        self.wallpaper_data = self.wallpaper_cards()
        for action in self.wallpaper_actions:
            action.setParent(None)
            action.deleteLater()
        self.wallpaper_actions.clear()
        self.wallpaper_apply_callbacks.clear()
        clear(self.wallpaper_stack)
        while self.grid.count():
            cell = self.grid.takeAt(0)
            if cell.widget() is not None:
                cell.widget().deleteLater()
        for index, item in enumerate(self.wallpaper_data):
            row = horizontal(10)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(label(item["name"], "strong"))
            words.addWidget(label(item["description"], "small"))
            row.addLayout(words, 1)
            detail_action = button("应用", item["apply"], "primary")
            row.addWidget(detail_action)
            row_widget = QWidget()
            row_widget.setLayout(row)
            self.wallpaper_stack.addWidget(row_widget)
            self.wallpaper_actions.append(detail_action)
            self.wallpaper_apply_callbacks.append(item["apply"])
            tile = WallpaperTile(item)
            self.grid.addWidget(tile, index // 5, index % 5)
            self.wallpaper_actions.append(tile.apply_button)
            self.wallpaper_apply_callbacks.append(item["apply"])
        self.content_changed.emit()

    def add_wallpaper(self):
        path = QFileDialog.getExistingDirectory(self, "选择 Lively 壁纸文件夹")
        if not path:
            return
        try:
            self.wallpaper_status.setText(wallpaper.apply_lively_wallpaper(path))
        except wallpaper.WallpaperDependencyMissing:
            self.install_host("lively")
        except wallpaper.WallpaperError as error:
            self.wallpaper_status.setText(str(error))
        except OSError:
            self.wallpaper_status.setText("无法打开这个文件夹，请检查路径和权限。")

    def install_host(self, key):
        name = wallpaper.dependency_name(key)
        answer = QMessageBox.question(
            self, "安装壁纸软件",
            f"是否通过 Windows 程序包管理器（WinGet）下载并安装 {name}？\n\n"
            "请按安装器提示操作。安装完成后，EveTech 会重新检查状态。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.wallpaper_status.setText(f"已取消安装 {name}。也可使用「官网」链接手动安装。")
            return
        self.wallpaper_status.setText(f"正在下载并安装 {name}，请留意安装器窗口…")

        def job():
            try:
                wallpaper.install_wallpaper_dependency(key)
                return f"{name} 已安装。"
            except wallpaper.WallpaperError as error:
                return str(error)

        def finished(text):
            self.wallpaper_status.setText(text)
            self.refresh()

        run_job(job, finished, lambda _name: finished(f"安装 {name} 失败，请稍后重试。"))

    def uninstall_host(self, key):
        name = wallpaper.dependency_name(key)
        answer = QMessageBox.question(
            self, "卸载壁纸软件",
            f"确定卸载 {name}？\n\n卸载后桌面会回到 Windows 背景；EveTech 不会删除你的壁纸文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.wallpaper_status.setText(f"已取消卸载 {name}。")
            return
        self.wallpaper_status.setText(f"正在卸载 {name}…")

        def job():
            try:
                return wallpaper.uninstall_wallpaper_dependency(key)
            except wallpaper.WallpaperError as error:
                return str(error)

        def finished(text):
            self.wallpaper_status.setText(text)
            self.refresh()

        run_job(job, finished, lambda _name: finished(f"卸载 {name} 失败，请稍后重试。"))

    def open_host(self, key):
        operation = wallpaper.open_lively if key == "lively" else wallpaper.launch_bing
        self.run_wallpaper(operation)

    # ------------------------------------------------------------------ 动作
    def run_wallpaper(self, operation):
        buttons = busy_buttons(self)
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
            refresh = getattr(self, "refresh", None)
            if refresh is not None:
                refresh()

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
                self.wallpaper_status.setText(
                    "已保存。还需在「设置 → 后台监视」开启「登录 Windows 后自动启动 EveTech」。")
            else:
                self.wallpaper_status.setText("Bing 壁纸登录设置已保存。")
            return
        previous = self.bing_at_login.blockSignals(True)
        self.bing_at_login.setChecked(self.values.get(key) == "1")
        self.bing_at_login.blockSignals(previous)
        self.wallpaper_status.setText("无法保存 Bing 壁纸登录设置。")
