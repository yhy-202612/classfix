"""Module list and the custom sidebar quick-entry selection."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QCheckBox, QVBoxLayout

from .widgets import button, horizontal, icon, label, panel
from .window import DEFAULT_RAIL_MODULES, MODULES, Page, module_titles


class ModulesPage(Page):
    def __init__(self, navigate, current_modules, apply_modules, save_values):
        super().__init__("模块列表", "查看全部模块，并在「自定义分页」中设置左侧快捷入口。")
        self.navigate = navigate
        self.current_modules = current_modules
        self.apply_modules = apply_modules
        self.save_values = save_values

        catalog, content = panel()
        content.addWidget(label("全部模块", "heading"))
        content.addWidget(label("设置、模块列表、工作台和诊断记录固定在顶部，其余模块可放进左侧快捷入口。", "muted"))
        for key, title, description in MODULES:
            row = horizontal(12)
            glyph = label("", wrap=False)
            glyph.setPixmap(icon(key, size=20).pixmap(QSize(20, 20)))
            row.addWidget(glyph)
            column = QVBoxLayout()
            column.setSpacing(3)
            column.addWidget(label(title, "strong"))
            column.addWidget(label(description, "small"))
            row.addLayout(column, 1)
            row.addWidget(button("打开", lambda _checked=False, route=key: self.navigate(route), "link", "arrow"))
            content.addLayout(row)
        self.body.addWidget(catalog)

        tabs, content = panel()
        content.addWidget(label("自定义分页", "heading"))
        content.addWidget(label("勾选要显示在左侧的快捷入口模块，至少保留一个。", "muted"))
        self.checks = {}
        for key, title, _description in MODULES:
            box = QCheckBox(title)
            box.setAccessibleName(f"快捷入口 · {title}")
            content.addWidget(box)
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

    def sync(self):
        chosen = set(self.current_modules())
        for key, box in self.checks.items():
            box.blockSignals(True)
            box.setChecked(key in chosen)
            box.blockSignals(False)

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
