"""Local wallpapers, the online catalog and playback hosts."""

from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from threading import Event

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import wallpaper, wallpaper_online as online
from .wallpaper_preview import InstallDialog, SceneDialog, apply_label
from ..startup import startup_enabled
from .glass import GlassSwitch
from .jobs import run_job
from .widgets import button, clear, horizontal, label, panel, rule
from .window import Page



GALLERY_TILE_CACHE = 30


@lru_cache(maxsize=48)
def _scaled_cover(path, _modified_ns):
    pixmap = QPixmap(path)
    if pixmap.isNull():
        return None
    return pixmap.scaled(300, 169,
                         Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)


class WallpaperTile(QFrame):
    """Fixed-height image preview and compact metadata/action."""

    def __init__(self, item, parent=None, defer_preview=False):
        super().__init__(parent)
        self.setObjectName("Panel")
        self.setProperty("wallpaperTile", True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 8)
        layout.setSpacing(4)
        self.preview = QLabel()
        self.preview.setObjectName("WallpaperPreview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedHeight(134 if item.get("online") else 82)
        self.preview.setMinimumWidth(48)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._source = item.get("thumbnail")
        self._preview_loaded = False
        self._item = item
        if not self._source:
            self._show_missing()
        elif not defer_preview:
            self.load_preview()
        layout.addWidget(self.preview)
        title = label(item["name"], "strong", wrap=False)
        title.setToolTip(item["name"])
        layout.addWidget(title)
        description = label(item["description"], "small", wrap=False)
        description.setToolTip(item["description"])
        layout.addWidget(description)
        self.apply_button = button(item.get("action", "应用"), item["apply"], "primary")
        self.apply_button.setAccessibleName(self.apply_button.text() + " · " + item["name"])
        if item.get("preview"):
            play = button("预览", item["preview"], "link")
            play.setAccessibleName("预览 · " + item["name"])
            row = horizontal(6) if item.get("online") else QVBoxLayout()
            row.addWidget(play)
            row.addWidget(self.apply_button, 1)
            layout.addLayout(row)
        else:
            layout.addWidget(self.apply_button)

    def _show_missing(self):
        self.preview.setText("暂无预览")
        self.preview.setAccessibleName(self._item["name"] + "，暂无预览")

    def load_preview(self):
        if self._preview_loaded:
            return
        self._preview_loaded = True
        if not self._source:
            self._show_missing()
            return
        source = Path(str(self._source))
        try:
            modified = source.stat().st_mtime_ns
        except OSError:
            modified = None
        pixmap = _scaled_cover(str(source), modified)
        if pixmap is None:
            self._show_missing()
            return
        self.preview.setPixmap(pixmap)

    def refresh_preview(self):
        self._preview_loaded = False
        self.load_preview()


def busy_buttons(page):
    """Every action that must stay disabled while one wallpaper job runs."""
    widgets = [getattr(page, name, None) for name in
               ("aurora_apply", "lively_open", "bing_open", "pause", "resume")]
    for _state, install, open_button, uninstall in getattr(page, "host_rows", {}).values():
        widgets.extend((install, open_button, uninstall))
    return [widget for widget in widgets if widget is not None]


def install_lively_dialog(page, done):
    dialog = InstallDialog(page.window())
    dialog.open()

    def job():
        try:
            wallpaper.install_lively(dialog.progress.emit, dialog.cancelled)
        except wallpaper.WallpaperError as error:
            return str(error)
        return ""

    def finished(error):
        dialog.accept()
        dialog.deleteLater()
        done(error)

    run_job(job, finished, lambda _: finished("下载或安装 Lively 失败，请检查磁盘空间和网络。"))


def install_question(key):
    if key == "lively":
        return "是否从 GitHub 下载 Lively 官方安装包（208 MB）？校验通过后将打开安装器。"
    return f"是否通过 WinGet 下载并安装 {wallpaper.dependency_name(key)}？"


class WallpaperPage(Page):
    def __init__(self, settings, save_values, open_startup=None, defer_load=False):
        super().__init__("壁纸管理", "选择壁纸后直接应用到桌面，由 Lively 播放。")
        self.loaded = False
        self.values = settings
        self.save_values = save_values
        self.open_startup = open_startup
        self.states = {}
        self.wallpaper_items = []
        self.wallpaper_actions = []
        self.wallpaper_apply_callbacks = []
        self.wallpaper_tiles = []
        self.grid_dirty = True
        self.scenes = online.catalog()
        self.library = "local"
        self.dialog = None
        self.online_columns = 0
        self.online_tiles = []
        self.online_state = None
        self.gallery_tiles = OrderedDict()
        self.source = "full"
        self.official = online.bundled_projects()
        self.catalog_checked = False
        self.loading = False
        self.offset = 0
        self.cover_cancel = Event()
        self.view_mode = settings.get("wallpaper_view_mode", "details")
        if self.view_mode not in ("details", "preview"):
            self.view_mode = "details"

        card, content = panel()
        row = horizontal(10)
        self.tabs = {}
        for key, name in (("local", "已下载"), ("online", "在线壁纸")):
            tab = button(name, lambda key=key: self.show_library(key))
            self.tabs[key] = tab
            row.addWidget(tab)
        row.addStretch()
        row.addWidget(button("刷新状态", self.refresh, "link"))
        content.addLayout(row)
        self.summary = label("正在检查 Lively 和 Bing 壁纸…", "muted")
        content.addWidget(self.summary)
        self.wallpaper_status = label("", "muted")
        content.addWidget(self.wallpaper_status)
        self.body.addWidget(card)

        self.sources = QWidget()
        switch = QHBoxLayout(self.sources)
        switch.setContentsMargins(0, 0, 0, 0)
        switch.addWidget(button("完整壁纸", lambda: self.select_source("full")))
        switch.addWidget(button("ESO 星空", lambda: self.select_source("eso")))
        switch.addWidget(button("Lively 动图", lambda: self.select_source("lively")))
        switch.addStretch()
        self.prev = button("上一页", lambda: self.turn(-6), "link")
        self.counter = label("", "small", wrap=False)
        self.next = button("下一页", lambda: self.turn(6), "link")
        for widget in (self.prev, self.counter, self.next):
            switch.addWidget(widget)
        self.body.addWidget(self.sources)
        self.gallery = QWidget()
        self.gallery.setObjectName("OnlineWallpapers")
        self.catalog_grid = QGridLayout(self.gallery)
        self.catalog_grid.setContentsMargins(0, 0, 0, 0)
        self.catalog_grid.setSpacing(14)
        self.body.addWidget(self.gallery)
        self.gallery.hide()

        card, content = panel()
        self.local_card = card
        row = horizontal(10)
        row.addWidget(label("我的壁纸", "heading"), 1)
        row.addWidget(label("显示方式", "muted", wrap=False))
        self.details_mode = button("详细信息", lambda: self.set_view_mode("details"), "link")
        self.details_mode.setCheckable(True)
        self.details_mode.setAccessibleName("详细信息模式")
        self.details_mode.setToolTip("以列表显示壁纸名称和来源")
        self.preview_mode = button("预览模式", lambda: self.set_view_mode("preview"), "link")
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
        content.addLayout(row)
        actions = horizontal(8)
        actions.addWidget(button("打开 Lively 库", lambda: self.run_wallpaper(wallpaper.open_lively), "link"))
        actions.addWidget(button("添加本地壁纸…", self.add_wallpaper, "link"))
        actions.addStretch()
        content.addLayout(actions)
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
        content.addWidget(rule())
        row = horizontal()
        self.pause = button("暂停", lambda: self.run_wallpaper(
            lambda: wallpaper.set_lively_playback(False)))
        self.resume = button("恢复", lambda: self.run_wallpaper(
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
        content.addWidget(label("Lively 使用官方安装包。Bing 安装与软件卸载使用 WinGet。", "muted"))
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
        self.set_view_mode(self.view_mode, persist=False)
        self.show_library("local")
        if not defer_load:
            self.refresh()

    def refresh_on_open(self):
        if not self.loaded:
            self.refresh()

    def show_library(self, key):
        self.library = key
        self.local_card.setVisible(key == "local")
        self.sources.setVisible(key == "online")
        self.gallery.setVisible(key == "online")
        for name, tab in self.tabs.items():
            tab.setProperty("role", "primary" if name == key else "secondary")
            tab.style().unpolish(tab)
            tab.style().polish(tab)
        if key == "online":
            self.refresh_gallery()
            self.load_official()
        self.content_changed.emit()

    def load_official(self):
        if self.catalog_checked or self.loading or self.source != "lively":
            return
        self.loading = True
        if not self.official:
            self.wallpaper_status.setText("正在获取 Lively 官网目录…")

        def received(items):
            self.loading = False
            self.catalog_checked = bool(items)
            if items:
                self.official = items
            if self.library == "online" and self.source == "lively":
                if not items:
                    self.wallpaper_status.setText("正在使用本地目录，点击「Lively 动图」重试联网。"
                                                  if self.official else "目录连接失败，点击「Lively 动图」重试。")
                elif self.wallpaper_status.text() == "正在获取 Lively 官网目录…":
                    self.wallpaper_status.setText("")
                self.refresh_gallery()

        run_job(online.official_catalog, received, lambda _: received([]))

    def select_source(self, key):
        self.source = key
        self.offset = 0
        self.wallpaper_status.setText("")
        self.refresh_gallery()
        self.load_official()

    def turn(self, delta):
        self.offset = max(0, self.offset + delta)
        self.refresh_gallery()

    def refresh_gallery(self):
        if self.source == "full":
            catalog = [*online.PROJECTS, *self.scenes]
        elif self.source == "lively":
            catalog = self.official
        else:
            catalog = self.scenes
        if not catalog:
            self.cover_cancel.set()
            self._clear_gallery_layout()
            self.online_tiles = []
            self.online_state = None
            self.prev.setEnabled(False)
            self.next.setEnabled(False)
            self.counter.setText("")
            self.wallpaper_status.setText("壁纸目录缺失，请检查安装文件。")
            self.content_changed.emit()
            return
        self.offset = min(self.offset, (len(catalog)-1)//6 * 6)
        self.prev.setEnabled(self.offset > 0)
        self.next.setEnabled(self.offset + 6 < len(catalog))
        title = {"full": "完整壁纸", "lively": "Lively 动图", "eso": "ESO"}[self.source]
        self.counter.setText(f"{title} · {self.offset//6+1} / {(len(catalog)+5)//6}")
        scenes = catalog[self.offset:self.offset+6]
        saved = [s.downloaded() for s in scenes]
        if self.online_state == (scenes, saved):
            return
        self.online_state = (scenes, saved)
        self.cover_cancel.set()
        self.cover_cancel = Event()
        self._clear_gallery_layout()
        self.online_tiles = []
        for scene, local in zip(scenes, saved):
            item = {
                "online": True, "name": scene.name, "thumbnail": scene.cover,
                "description": scene.details, "action": apply_label(scene, local),
                "preview": lambda s=scene: self.open_scene(s, "preview"),
                "apply": lambda s=scene: self.open_scene(s, "apply"),
            }
            tile = self.gallery_tiles.get(scene)
            if tile is None:
                tile = WallpaperTile(item)
                self.gallery_tiles[scene] = tile
                while len(self.gallery_tiles) > GALLERY_TILE_CACHE:
                    _old, stale = self.gallery_tiles.popitem(last=False)
                    if stale not in self.online_tiles:
                        stale.deleteLater()
            else:
                self.gallery_tiles.move_to_end(scene)
                tile.apply_button.setText(item["action"])
                tile.apply_button.setAccessibleName(item["action"] + " · " + scene.name)
                tile.refresh_preview()
            tile.show()
            self.online_tiles.append(tile)
            if isinstance(scene, online.Project) and not scene.cover.exists():
                self.fetch_cover(scene, tile, self.cover_cancel)
        self.online_columns = 0
        self.reflow_gallery()
        self.content_changed.emit()

    def _clear_gallery_layout(self):
        while self.catalog_grid.count():
            cell = self.catalog_grid.takeAt(0)
            if cell.widget() is not None:
                cell.widget().hide()

    def fetch_cover(self, scene, tile, cancel):
        def loaded(path):
            if path and not cancel.is_set() and tile in self.online_tiles:
                image = QPixmap(str(path))
                if not image.isNull():
                    tile.preview.setPixmap(image.scaled(300, 169, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                        Qt.TransformationMode.SmoothTransformation))
                    self.content_changed.emit()

        def missing(_):
            if not cancel.is_set() and tile in self.online_tiles:
                self.wallpaper_status.setText("部分封面暂时不可用，仍可直接应用壁纸。")

        run_job(lambda: online.artwork(scene, True, cancel, lambda *_: None), loaded, missing)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow_gallery()

    def reflow_gallery(self):
        columns = 3 if self.width() >= 850 else 2 if self.width() >= 535 else 1
        if self.online_tiles and self.online_columns != columns:
            self.online_columns = columns
            for i, tile in enumerate(self.online_tiles):
                self.catalog_grid.removeWidget(tile)
                self.catalog_grid.addWidget(tile, i // columns, i % columns)

    def open_scene(self, scene, action):
        if self.dialog is not None or not self.aurora_apply.isEnabled():
            return
        self.dialog = SceneDialog(self, scene)
        self.dialog.finished.connect(lambda: setattr(self, "dialog", None))
        self.dialog.open()
        self.dialog.fetch(action)

    # ------------------------------------------------------------------ 状态
    def set_view_mode(self, mode, persist=True):
        if mode not in ("details", "preview"):
            return False
        self.view_mode = mode
        self.details_mode.setChecked(mode == "details")
        self.preview_mode.setChecked(mode == "preview")
        self.wallpaper_list.setVisible(mode == "details")
        self.grid_container.setVisible(mode == "preview")
        if mode == "preview" and hasattr(self, "wallpaper_data"):
            if self.grid_dirty:
                self._build_grid()
            else:
                for tile in self.wallpaper_tiles:
                    tile.load_preview()
        if persist and self.values.get("wallpaper_view_mode") != mode:
            if self.save_values({"wallpaper_view_mode": mode}):
                self.values["wallpaper_view_mode"] = mode
        self.content_changed.emit()
        return True

    def refresh(self):
        states = {key: wallpaper.dependency_state(key) for key in ("lively", "bing")}
        self.states = states
        self.loaded = True
        parts = []
        for key, (state_label, install, open_button, uninstall) in self.host_rows.items():
            state = states[key]
            available = state.get("available", state["installed"])
            unknown = state["running"] is None and not available
            status = "运行中" if state["running"] else "已安装" if state["installed"] else "未安装"
            if unknown:
                status = "检测失败，请刷新"
            elif state["running"] and not available:
                status = "运行中，无法读取路径"
            elif state.get("store"):
                status += "（商店版）"
            parts.append(f"{state['name']} · {status}")
            state_label.setText(status)
            install.setVisible(not state["installed"] and not unknown)
            uninstall.setVisible(available and not state.get("store"))
            open_button.setEnabled(available)
        self.summary.setText(" · ".join(parts))
        self.refresh_wallpapers()
        self.content_changed.emit()

    def wallpaper_cards(self):
        cards = [{"name": "极光天幕 2.3", "description": "EveTech 内置 · 由 Lively 播放",
                  "thumbnail": wallpaper.aurora_source() / "thumbnail.jpg",
                  "apply": lambda: self.run_wallpaper(wallpaper.apply_aurora)}]
        for scene in (*online.PROJECTS, *self.scenes, *self.official):
            if scene.downloaded():
                cards.append({"name": scene.name, "description": scene.details, "thumbnail": scene.cover,
                              "preview": lambda s=scene: self.open_scene(s, "preview"),
                              "apply": lambda s=scene: self.open_scene(s, "apply")})
        if self.states.get("bing", {}).get("installed"):
            cards.append({"name": "Bing 每日壁纸", "description": "微软每日图片 · 由 Bing 壁纸更新",
                          "thumbnail": wallpaper.bing_thumbnail(),
                          "apply": lambda: self.run_wallpaper(wallpaper.launch_bing)})
        for item in wallpaper.lively_wallpapers():
            if Path(item["path"]).name.startswith(("EveTech-AuroraSky-", "EveTech-Project-")):
                continue
            cards.append({"name": item["name"],
                          "description": "Lively 壁纸库 · " + (item["type"] or "本机壁纸"),
                          "thumbnail": Path(item["path"]) / "thumbnail.jpg",
                          "apply": lambda path=item["path"]: self.run_wallpaper(
                              lambda: wallpaper.apply_lively_wallpaper(path))})
        return cards

    def refresh_wallpapers(self):
        if self.online_tiles:
            self.refresh_gallery()
        self.wallpaper_data = self.wallpaper_cards()
        for action in self.wallpaper_actions:
            action.setParent(None)
            action.deleteLater()
        self.wallpaper_actions.clear()
        self.wallpaper_apply_callbacks.clear()
        self.wallpaper_tiles.clear()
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
            if item.get("preview"):
                row.addWidget(button("预览", item["preview"], "link"))
            detail_action = button("应用", item["apply"], "primary")
            row.addWidget(detail_action)
            row_widget = QWidget()
            row_widget.setLayout(row)
            self.wallpaper_stack.addWidget(row_widget)
            self.wallpaper_actions.append(detail_action)
            self.wallpaper_apply_callbacks.append(item["apply"])
        self.grid_dirty = True
        if self.view_mode == "preview":
            self._build_grid()
        self.content_changed.emit()

    def _build_grid(self):
        while self.grid.count():
            cell = self.grid.takeAt(0)
            if cell.widget() is not None:
                cell.widget().deleteLater()
        self.wallpaper_tiles.clear()
        for index, item in enumerate(self.wallpaper_data):
            tile = WallpaperTile(item)
            self.wallpaper_tiles.append(tile)
            self.grid.addWidget(tile, index // 5, index % 5)
        self.grid_dirty = False

    def add_wallpaper(self):
        path = QFileDialog.getExistingDirectory(self, "选择 Lively 壁纸文件夹")
        if not path:
            return
        self.run_wallpaper(lambda: wallpaper.apply_lively_wallpaper(path))

    def install_host(self, key):
        if key == "lively":
            # The player may have started since this page was opened.
            self.refresh()
            if self.states[key]["installed"] or self.states[key]["running"] is None:
                self.wallpaper_status.setText("已刷新 Lively 状态，请查看「壁纸软件」。")
                return
        name = wallpaper.dependency_name(key)
        answer = QMessageBox.question(
            self, "安装壁纸软件",
            install_question(key) + "\n\n"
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

        if key == "lively":
            install_lively_dialog(self, lambda error: finished(error or "Lively 安装器已完成。"))
        else:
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
                if dependency is not None and dependency.key != "lively":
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
                f"未找到 {result.name}。" + install_question(result.key) + "\n\n"
                "请按安装器提示操作。安装完成后，EveTech 会再次尝试启用壁纸。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                finished(f"已取消安装 {result.name}。也可使用面板上的官方下载链接。")
                return
            self.wallpaper_status.setText(f"正在下载并安装 {result.name}，请留意安装器窗口…")
            if result.key == "lively":
                install_lively_dialog(self, lambda error: finished(error) if error else
                                      run_job(lambda: job(result), finished, failed))
            else:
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
