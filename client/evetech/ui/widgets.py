from functools import lru_cache

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from .glass import GlassButton, GlassPanel

ICONS = {
    "warning": '<path d="M10.3 4a2 2 0 0 1 3.4 0l8.1 14a2 2 0 0 1-1.7 3H3.9a2 2 0 0 1-1.7-3zM12 9v5m0 3h.01"/>',
    "muted": '<path d="M3 9h4l5-4v14l-5-4H3zM16 10l5 5m0-5-5 5"/>',
    "memory": '<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3M9 9h6v6H9z"/>',
    "close": '<path d="m6 6 12 12M6 18 18 6"/>',
    "home": '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
    "aid": '<path d="M13 2 3 14h8l-1 8 11-12h-8z"/>',
    "video": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/>',
    "audio": '<path d="M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m2.5-10.5a9 9 0 0 1 0 13"/>',
    "check": '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M8 5V3m8 2V3M8 13l3 3 5-6"/>',
    "history": '<path d="M3 12a9 9 0 1 0 3-7M3 4v6h6m3-3v5l3 2"/>',
    "repairs": '<path d="M14.5 6.5a3.5 3.5 0 0 0-4.9 4.9L4 17l3 3 5.6-5.6a3.5 3.5 0 0 0 4.9-4.9l-2.3 2.3-2-2z"/>',
    "settings": '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2"/>',
    "arrow": '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    "logo": '<path d="M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11H3zM8 21h8m-4-5v5M6 10h3l2-3 2 6 2-3h3"/>',
    "goose": '<path d="M5 19c1.5-1 2-3 2-5a4 4 0 0 1 8 0c0 1.6-.6 2.6-.6 4 0 2 1.2 3 2.6 4"/><circle cx="12" cy="6" r="1.2"/><path d="M20 11.5 18 13l2 2"/>',
    "wallpaper": '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M7 13l3-3 3 3 2-2 2 2M9 21h6"/>',
    "transfer": '<path d="M3 7h17l-4-4m5 14H4l4 4M4 7v4m16 2v4"/>',
    "account": '<circle cx="12" cy="8" r="3.5"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/>',
    "ppt_track": '<rect x="3" y="4" width="18" height="12" rx="2"/><circle cx="12" cy="10" r="2.6"/><path d="M9 20h6m-3-4v4"/>',
}


@lru_cache(maxsize=128)
def icon(name, color="#747985", size=18):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><g fill="none" stroke="{color}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g></svg>'
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


class StatusLabel(QLabel):
    textChanged = Signal(str)

    def setText(self, text):
        if self.text() != text:
            super().setText(text)
            self.textChanged.emit(text)


def label(text, role="", wrap=True):
    widget = StatusLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setText(text)
    widget.setWordWrap(wrap)
    if role:
        widget.setProperty("role", role)
    return widget


def button(text, action, role="", glyph=None):
    widget = GlassButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if role:
        widget.setProperty("role", role)
    if glyph:
        widget.setIcon(icon(glyph, "#ffffff" if role == "primary" else "#747985"))
    widget.clicked.connect(lambda _checked=False: action())
    return widget


def panel(margins=18, spacing=9):
    widget = GlassPanel()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.setSpacing(spacing)
    return widget, layout


def horizontal(spacing=10):
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    return layout


def rule():
    widget = QFrame()
    widget.setObjectName("Rule")
    widget.setFixedHeight(1)
    return widget


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()
        if item.layout() is not None:
            clear(item.layout())
