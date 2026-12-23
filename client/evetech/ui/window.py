from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QScrollArea, QScroller,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .. import VERSION
from .glass import GlassNavigation, SlidingStack
from .widgets import button, horizontal, icon, label, panel, rule


NAV = (
    ("settings", "设置"),
    ("modules", "模块列表"),
    ("home", "设备工作台"),
    ("history", "诊断记录"),
    ("repairs", "本机修复中心"),
    ("aid", "故障急救"),
    ("video", "PPT 视频诊断"),
    ("audio", "声音诊断"),
    ("check", "课前巡检"),
    ("ppt_track", "PPT 跟踪"),
    ("goose", "桌鹅"),
    ("wallpaper", "壁纸管理"),
    ("transfer", "文件传输"),
    ("account", "账号与积分"),
)
HEADER_ROUTES = {"settings", "modules", "home", "history"}
# 左侧快捷入口可选模块，按此顺序显示。
MODULES = (
    ("aid", "故障急救", "按课堂症状快速进入对应检查。"),
    ("video", "PPT 视频诊断", "检查课件视频引用、编码，并可直接播放。"),
    ("repairs", "本机修复中心", "查看已修改课件和备份，恢复原课件或批量重链接视频。"),
    ("audio", "声音诊断", "读取系统音量、输出设备与 PowerPoint 音量。"),
    ("check", "课前巡检", "检查声音、显示、网络和教学设备状态。"),
    ("ppt_track", "PPT 跟踪", "查看 PowerPoint 进程、课件和打开失败的详细日志。"),
    ("goose", "桌鹅", "启用课堂桌鹅、触摸键盘，并管理安装与停步参数。"),
    ("wallpaper", "壁纸管理", "预览和下载在线动态壁纸，切换内置极光或本机 Lively 壁纸。"),
    ("transfer", "文件传输", "用手机和这台电脑互传文件；默认使用 EveTech 原生传输，也可切换到微信文件传输助手。"),
    ("account", "账号与积分", "登录账号、查看积分，并按用途启动云端 AI 诊断。"),
)
# 默认只把原来的四个诊断模块和 PPT 跟踪放进左侧；其余模块在模块列表里按需添加。
DEFAULT_RAIL_MODULES = ("aid", "video", "audio", "check", "ppt_track")


def module_titles(keys):
    titles = {key: title for key, title, _description in MODULES}
    return "、".join(titles[key] for key in keys if key in titles)


def parse_rail_modules(value):
    """Parse the saved quick-entry setting; unknown or empty values fall back to defaults."""
    keys = [item.strip() for item in str(value or "").split(",") if item.strip()]
    chosen = [key for key, _title, _description in MODULES if key in set(keys)]
    return chosen or list(DEFAULT_RAIL_MODULES)


def enable_touch_scroll(area):
    # TouchGesture leaves mouse drags and wheel events on the normal widget path.
    QScroller.grabGesture(area.viewport(), QScroller.ScrollerGestureType.TouchGesture)


class Page(QWidget):
    content_changed = Signal()

    def __init__(self, title, description):
        super().__init__()
        self.heading = title
        self.description = description
        self.setObjectName("Page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 26, 34, 30)
        outer.setSpacing(7)
        outer.addWidget(label(title, "title"))
        outer.addWidget(label(description, "muted"))
        outer.addSpacing(15)
        self.body = QVBoxLayout()
        self.body.setSpacing(16)
        outer.addLayout(self.body)
        outer.addStretch(1)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EveTech · 课堂故障诊断与急救助手")
        self.setWindowIcon(icon("logo", size=32))
        self.resize(1180, 805)
        self.setMinimumSize(810, 580)
        self.pages = {}
        self.nav_buttons = {}
        self.background_enabled = False
        self.allow_exit = False
        root = QWidget()
        root.setObjectName("Root")
        # The glass workbench is a single persistent document. The native pages
        # remain the controllers and a complete fallback for classic mode.
        self.surfaces = QStackedWidget()
        self.surfaces.addWidget(root)
        self.setCentralWidget(self.surfaces)
        self.capture_button = None
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("Bar")
        bar.setFixedHeight(74)
        tools = QHBoxLayout(bar)
        tools.setContentsMargins(20, 0, 20, 0)
        tools.setSpacing(12)
        mark = label("")
        mark.setPixmap(icon("logo", "#696e7b", 27).pixmap(QSize(27, 27)))
        brand = horizontal(8)
        brand.addWidget(mark)
        brand.addWidget(label("EveTech", "brand", wrap=False))
        tools.addLayout(brand)
        tools.addStretch(1)
        segments = QFrame()
        segments.setObjectName("SegmentBar")
        segment_row = QHBoxLayout(segments)
        segment_row.setContentsMargins(5, 4, 5, 4)
        segment_row.setSpacing(3)
        tools.addWidget(segments, alignment=Qt.AlignmentFlag.AlignVCenter)
        tools.addStretch(1)
        self.bar_extra = horizontal(10)
        tools.addLayout(self.bar_extra)
        outer.addWidget(bar)
        workspace = horizontal(0)
        rail = QWidget()
        rail.setObjectName("Rail")
        rail.setFixedWidth(198)
        self.rail_layout = QVBoxLayout(rail)
        self.rail_layout.setContentsMargins(12, 30, 12, 20)
        self.rail_layout.setSpacing(6)
        self.rail_layout.addWidget(label("   快捷入口", "railLabel"))
        self.rail_layout.addSpacing(7)
        self.group = QButtonGroup(self)
        self.rail_buttons = {}
        for key, title in NAV:
            in_header = key in HEADER_ROUTES
            role = "segment" if in_header else "nav"
            item = button(title, lambda _checked=False, route=key: self.navigate(route), role,
                          None if in_header else key)
            item.setCheckable(True)
            item.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            item.setIconSize(QSize(17, 17))
            self.group.addButton(item)
            (segment_row if in_header else self.rail_layout).addWidget(item)
            self.nav_buttons[key] = item
            if not in_header:
                self.rail_buttons[key] = item
        self.rail_modules = list(DEFAULT_RAIL_MODULES)
        self.current_key = None
        self.nav_lens = GlassNavigation(segments)
        self.rail_layout.addStretch()
        self.rail_layout.addWidget(rule())
        self.rail_layout.addSpacing(7)
        self.rail_layout.addWidget(label("本地检测 · 默认离线", "small"))
        version = label(f"版本 {VERSION}", "small", wrap=False)
        version.setObjectName("RailVersion")
        self.rail_layout.addWidget(version)
        workspace.addWidget(rail)
        self.rail_lens = GlassNavigation(rail)
        self.stack = SlidingStack()
        workspace.addWidget(self.stack, 1)
        outer.addLayout(workspace, 1)

    def add_page(self, key, page):
        # Wrap a page in its scroll area only when it is first visited. Keeping
        # the page object available avoids changing callers that inspect pages,
        # while skipping the expensive Qt polish for pages never opened.
        self.pages[key] = (page, None)

    def _viewport_for(self, key):
        page, viewport = self.pages[key]
        if viewport is None:
            viewport = QScrollArea()
            viewport.setWidgetResizable(True)
            viewport.setWidget(page)
            if not getattr(page, "scrolls_internally", False):
                enable_touch_scroll(viewport)
            self.stack.addWidget(viewport)
            self.pages[key] = (page, viewport)
        return viewport

    def set_account_bar(self, widget):
        """把账号栏挂到顶部栏最右侧（未登录时显示登录入口）。"""
        self.account_bar = widget
        self.bar_extra.addWidget(widget)
        return widget

    def set_rail_modules(self, keys):
        """Show only the selected quick-entry modules; keep at least one."""
        chosen = [key for key, _title, _description in MODULES if key in set(keys)]
        if not chosen:
            chosen = list(DEFAULT_RAIL_MODULES)
        self.rail_modules = chosen
        for key, item in self.rail_buttons.items():
            item.setVisible(key in chosen)
        if self.current_key in self.rail_buttons and self.current_key not in chosen and "modules" in self.pages:
            self.navigate("modules")
        self.rail_lens.select(self.rail_buttons.get(self.current_key) if self.current_key in chosen else None)
        self.sync_workspace()
        return list(chosen)

    def rail_quick_modules(self):
        return list(self.rail_modules)

    def sync_workspace(self):
        if "settings" in self.pages:
            preferences = self.pages["settings"][0]
            using_web = getattr(preferences, "using_web", None)
            if callable(using_web) and using_web():
                preferences.controls_bridge.schedule()

    def navigate(self, key):
        previous = self.current_key
        if previous == "transfer" and key != previous:
            self.pages[previous][0].end_session()
        if self.current_key == "audio" and key != "audio":
            tuner = getattr(self.pages["audio"][0], "tuner", None)
            if tuner is not None:
                tuner.stop_sync()
        page, viewport = self.pages[key]
        if viewport is None:
            viewport = self._viewport_for(key)
        # 桌鹅与壁纸是独立模块：即使设置页在用玻璃壳，也要显示各自的原生页面。
        # 旧版入口经由 SettingsPage.open_section() 调到这里，不能再折回设置，否则会互相递归。
        routes = list(dict(NAV))
        forward = self.current_key is None or routes.index(key) > routes.index(self.current_key)
        self.stack.present(viewport, 1 if forward else -1)
        self.stack.setAccessibleName(dict(NAV)[key])
        self.current_key = key
        self.nav_buttons[key].setChecked(True)
        self.nav_lens.select(self.nav_buttons[key] if key in HEADER_ROUTES else None)
        self.rail_lens.select(self.rail_buttons.get(key) if key in self.rail_modules else None)
        if "transfer" in (previous, key) and "settings" in self.pages:
            switching_to_native = key == "transfer" and self.surfaces.currentIndex() != 0
            self.pages["settings"][0].select_surface()
            if switching_to_native:
                # Flush the complete Qt surface as soon as the glass HWND hides,
                # before the deferred transfer session creates its own HWND.
                self.surfaces.currentWidget().repaint()
        if hasattr(page, "refresh_on_open"):
            page.refresh_on_open()
        self.sync_workspace()
        return page

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "account_bar"):
            wide = event.size().width() >= 960
            for item in (self.account_bar.avatar, self.account_bar.primary, self.account_bar.secondary):
                item.setVisible(wide)

    def closeEvent(self, event):
        if self.background_enabled and not self.allow_exit:
            event.ignore()
            self.hide()
            tray = getattr(self, "tray", None)
            if tray and not getattr(self, "_hide_notice_shown", False):
                tray.showMessage("EveTech 仍在运行", "正在后台监视 PowerPoint。双击托盘图标可重新打开。",
                                 tray.MessageIcon.Information, 3500)
                self._hide_notice_shown = True
            return
        super().closeEvent(event)


class HomePage(Page):
    def __init__(self, navigate, inspect, load_overview=None):
        super().__init__("课堂设备工作台", "快速定位课堂设备故障，检查修复效果。")
        self.load_overview = load_overview
        actions, action_layout = panel()
        row = horizontal()
        row.addWidget(label("课前检查", "heading"))
        row.addStretch()
        row.addWidget(button("开始检查", inspect, "primary", "arrow"))
        action_layout.addLayout(row)
        action_layout.addWidget(label("检查声音、显示连接、网络和 PowerPoint。", "muted"))
        self.body.addWidget(actions)
        overview = horizontal(14)
        health, health_layout = panel()
        health_layout.addWidget(label("设备状态", "heading"))
        self.health = label("尚未检测 · 运行课前检查获取本机状态。", "muted")
        health_layout.addWidget(self.health)
        overview.addWidget(health, 1)
        history, history_layout = panel()
        history_layout.addWidget(label("最近诊断", "heading"))
        self.history = label("还没有诊断记录。", "muted")
        history_layout.addWidget(self.history)
        history_layout.addWidget(button("查看记录", lambda: navigate("history"), "link", "arrow"),
                                 alignment=Qt.AlignmentFlag.AlignLeft)
        overview.addWidget(history, 1)
        self.body.addLayout(overview)
        self.body.addWidget(label("常见故障", "heading"))
        for title, detail, route in (
            ("PPT 视频播不出来", "检查视频链接、容器和音视频编码。", "video"),
            ("教室没有声音", "检查系统音量、默认输出及 PowerPoint 应用音量。", "audio"),
        ):
            card, box = panel(14)
            row = horizontal()
            glyph = label("")
            glyph.setProperty("glyph", route)
            glyph.setPixmap(icon(route, size=21).pixmap(QSize(21, 21)))
            row.addWidget(glyph)
            lines = QVBoxLayout()
            lines.setSpacing(3)
            lines.addWidget(label(title, "strong"))
            lines.addWidget(label(detail, "small"))
            row.addLayout(lines, 1)
            row.addWidget(button("开始诊断", lambda _checked=False, key=route: navigate(key), "link", "arrow"))
            box.addLayout(row)
            self.body.addWidget(card)


    def refresh_on_open(self):
        if self.load_overview:
            self.load_overview()


class AidPage(Page):
    def __init__(self, video, audio, check):
        super().__init__("故障急救", "选出课堂上正在发生的问题。")
        for title, description, action in (
            ("A  点击视频没有反应", "先看原视频和放映触发方式。", lambda: video("click")),
            ("B  提示无法播放或格式不支持", "优先检查媒体链接和实际编码。", lambda: video("format")),
            ("C  黑屏、卡顿或画面异常", "检查视频参数、播放范围和外接屏幕。", lambda: video("picture")),
            ("D  有画面但没有声音", "检查音频轨道、系统输出和应用音量。", lambda: video("silent")),
            ("电脑整体没有声音", "查看总音量、混音器和输出设备。", audio),
            ("教学屏幕或设备连接异常", "查看显示器、音频和网络状态。", check),
        ):
            card, box = panel(12)
            row = horizontal()
            column = QVBoxLayout()
            column.setSpacing(3)
            column.addWidget(label(title, "strong"))
            column.addWidget(label(description, "small"))
            row.addLayout(column, 1)
            row.addWidget(button("进入", action, "link", "arrow"))
            box.addLayout(row)
            self.body.addWidget(card)
