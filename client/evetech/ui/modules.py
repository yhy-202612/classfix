"""Module list and the custom sidebar quick-entry selection."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QGridLayout, QVBoxLayout

from .glass import GlassSwitch
from .widgets import button, horizontal, icon, label, panel
from .window import DEFAULT_RAIL_MODULES, MODULES, Page, module_titles


class ModulesPage(Page):
    def __init__(self, navigate, current_modules, apply_modules, save_values):
        super().__init__("模块列表", "打开诊断与教学工具，或在下方自定义左侧快捷入口。")
        self.navigate = navigate
        self.current_modules = current_modules
        self.apply_modules = apply_modules
        self.save_values = save_values

        self.catalog = QGridLayout()
        self.catalog.setSpacing(12)
        self.tiles = []
        self.columns = 0
        for key, title, description in MODULES:
            tile, content = panel(16, 7)
            row = horizontal(10)
            glyph = label("", wrap=False)
            glyph.setProperty("glyph", key)
            glyph.setPixmap(icon(key, size=22).pixmap(QSize(22, 22)))
            row.addWidget(glyph)
            row.addWidget(label(title, "strong", wrap=False), 1)
            launch = button("打开", lambda _checked=False, route=key: self.navigate(route), "link", "arrow")
            launch.setAccessibleName("打开" + title)
            row.addWidget(launch)
            content.addLayout(row)
            content.addWidget(label(description, "small"))
            self.tiles.append(tile)
        self.reflow()
        self.body.addLayout(self.catalog)

        tabs, content = panel()
        content.addWidget(label("自定义分页", "heading"))
        content.addWidget(label("勾选要显示在左侧的快捷入口模块，至少保留一个。", "muted"))
        self.checks = {}
        choices = QGridLayout()
        content.addLayout(choices)
        for key, title, _description in MODULES:
            box = GlassSwitch(title)
            box.setAccessibleName(f"快捷入口 · {title}")
            choices.addWidget(box, len(self.checks) // 2, len(self.checks) % 2)
            self.checks[key] = box
        actions = horizontal(10)
        actions.addWidget(button("保存快捷入口", self.save, "primary"))
        actions.addWidget(button("恢复默认", self.reset, "link"))
        actions.addStretch(1)
        content.addLayout(actions)
        self.status = label("", "muted")
        content.addWidget(self.status)
        self.body.addWidget(tabs)
        self.sync()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()

    def reflow(self):
        columns = 2 if self.width() >= 770 else 1
        if columns != self.columns:
            self.columns = columns
            for index, tile in enumerate(self.tiles):
                self.catalog.removeWidget(tile)
                self.catalog.addWidget(tile, index // columns, index % columns)

    def sync(self):
        chosen = set(self.current_modules())
        for key, box in self.checks.items():
            box.setChecked(key in chosen)

    def selected(self):
        return [key for key, _title, _description in MODULES if self.checks[key].isChecked()]

    def save(self):
        keys = self.selected()
        if not keys:
            self.status.setText("至少保留一个快捷入口模块，才能保存。")
            return False
        if not self.save_values({"rail_modules": ",".join(keys)}):
            self.status.setText("无法保存设置，请检查本地数据目录的写入权限。")
            return False
        applied = self.apply_modules(keys)
        self.sync()
        self.status.setText("已保存：左侧显示" + module_titles(applied) + "。")
        return True

    def reset(self):
        for key, box in self.checks.items():
            box.setChecked(key in DEFAULT_RAIL_MODULES)
        self.save()

    def refresh_on_open(self):
        self.sync()
