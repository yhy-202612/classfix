"""Small, resolution-independent palette previews for the native settings view."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy


class ThemeOption(QAbstractButton):
    """One accessible radio-style choice. No web surface or image assets."""

    def __init__(self, title, colors):
        super().__init__()
        self.colors = colors
        self.setText(title)
        self.setAccessibleName(title)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(72)

    def sizeHint(self):
        return QSize(128, 134)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        colors = self.colors
        active = self.isChecked()
        outer = QRectF(self.rect()).adjusted(2, 2, -2, -33)
        edge = palette.link().color() if active or self.hasFocus() else QColor(colors["edge"])
        if self.hasFocus():
            p.setPen(QPen(palette.link().color(), 1, Qt.PenStyle.DotLine))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 12, 12)
        p.setPen(QPen(edge, 2 if active else 1))
        p.setBrush(QColor(colors["selected" if self.underMouse() or self.isDown() else "rail"]))
        p.drawRoundedRect(outer, 10, 10)

        # Draw a miniature of the native workbench in the candidate palette.
        p.save()
        p.translate(outer.left(), outer.top() + (1 if self.isDown() else 0))
        w = outer.width()
        left = w * .085
        side = w * .31
        body = w - side - 2 * left
        p.setPen(Qt.PenStyle.NoPen)

        def block(x, y, width, height, color, radius=2):
            p.setBrush(QColor(colors[color]))
            p.drawRoundedRect(QRectF(x, y, width, height), radius, radius)

        block(left, 15, w - 2 * left, 70, "edge", 6)
        block(left + 1, 16, w - 2 * left - 2, 68, "panel", 5)
        block(left + 6, 22, w * .15, 4, "ink")
        block(w - left - 11, 21, 6, 6, "solid", 3)
        block(left + 1, 33, w - 2 * left - 2, 1, "line", 0)
        block(left + 5, 41, side - 10, 7, "solid", 3)
        for y in (54, 63, 72):
            block(left + 6, y, side - 12, 3, "edge")
        block(left + side, 34, body - 1, 49, "bg", 3)
        x = left + side + 6
        block(x, 42, body * .47, 5, "ink")
        block(x, 54, body - 12, 3, "edge")
        block(x, 61, body * .44, 3, "edge")
        block(x, 70, body * .4, 8, "solid", 4)
        p.restore()

        p.setPen(palette.windowText().color())
        font = self.font()
        font.setBold(active)
        p.setFont(font)
        p.drawText(QRectF(2, outer.bottom() + 2, outer.width() - 19, 29),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        x, y = self.width() - 10, self.height() - 16
        p.setPen(QPen(palette.link().color() if active else palette.mid().color(), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(x - 6, y - 6, 12, 12))
        if active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(palette.link())
            p.drawEllipse(QRectF(x - 3.5, y - 3.5, 7, 7))
        p.end()
