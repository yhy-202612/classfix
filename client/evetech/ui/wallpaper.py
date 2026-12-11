"""Wallpaper module: Aurora and Bing wallpapers with dependency installation."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from .. import wallpaper
from ..startup import startup_enabled
from .glass import GlassSwitch
from .jobs import run_job
from .widgets import button, horizontal, label, panel
from .window import Page


class WallpaperPage(Page):
    def __init__(self, settings, save_values, open_startup=None):
        super().__init__("壁纸", "应用极光天幕或 Bing 每日壁纸；缺少依赖时可按提示安装。")
        self.values = settings
        self.save_values = save_values
        self.open_startup = open_startup
        block, content = panel()
        content.addWidget(label("极光天幕 2.3", "heading"))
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

        content.addWidget(label("Bing 每日壁纸", "heading"))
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
        self.body.addWidget(block)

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
                self.wallpaper_status.setText(
                    "已保存。还需在「设置 → 后台监视」开启「登录 Windows 后自动启动 EveTech」。")
            else:
                self.wallpaper_status.setText("Bing 壁纸登录设置已保存。")
            return
        previous = self.bing_at_login.blockSignals(True)
        self.bing_at_login.setChecked(self.values.get(key) == "1")
        self.bing_at_login.blockSignals(previous)
        self.wallpaper_status.setText("无法保存 Bing 壁纸登录设置。")
