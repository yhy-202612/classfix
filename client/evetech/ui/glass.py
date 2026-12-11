"""Native glass controls and cached backdrop refraction for the workbench."""

from math import hypot

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QRectF, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QStyle, QStyleOptionButton, QWidget


def glass_enabled():
    app = QApplication.instance()
    return bool(app and app.property("evetechGlass"))


def vertical_gradient(rect, *stops):
    result = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for position, color in stops:
        result.setColorAt(position, QColor(color))
    return result


def draw_lens(painter, backdrop, bounds, radius, strength):
    """Displace a previously rendered backdrop within a rounded lens.

    Edge displacement adapted from Liquid Glass refractionMap.ts, © 2026
    Bilal Abdullah Gürşen, MIT. See licenses/liquid-glass-MIT.txt.
    The source image uses logical pixels and includes a margin around the lens.
    """
    x0, y0, width, height = bounds.getRect()
    half_width, half_height = width / 2, height / 2
    half_minimum = min(half_width, half_height)
    sample = backdrop.copy(bounds)
    for y in range(height):
        py = y + .5 - half_height
        dy = abs(py) - (half_height - radius)
        for x in range(width):
            px = x + .5 - half_width
            dx = abs(px) - (half_width - radius)
            distance = hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - radius
            if not -half_minimum * .6 < distance < 1.5:
                continue
            ratio = 1 - abs(distance) / half_minimum
            edge = min(max((1.5 - distance) / 2, 0), 1)
            scale = strength * ratio ** 8 * edge * edge * (3 - 2 * edge) / max(hypot(px, py), .0001)
            sx, sy = x0 + x - round(px * scale), y0 + y - round(py * scale)
            sample.setPixel(x, y, backdrop.pixel(sx, sy))

    rect = QRectF(bounds)
    clip = QPainterPath()
    clip.addRoundedRect(rect, radius, radius)
    painter.save()
    painter.fillPath(clip.translated(0, 5), QColor(4, 20, 54, 62))
    painter.setClipPath(clip)
    painter.drawImage(bounds.topLeft(), sample)
    painter.fillPath(clip, vertical_gradient(rect, (0, "#51e5f6ff"), (.52, "#11e5f6ff"), (1, "#373290ea")))
    painter.restore()
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0, QColor("#f2edfbff"))
    rim.setColorAt(.40, QColor("#6dd6f6ff"))
    rim.setColorAt(.68, QColor("#2861aff0"))
    rim.setColorAt(1, QColor("#c2a4dcff"))
    painter.setPen(QPen(rim, 1.4))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(clip)


class GlassNavigation(QWidget):
    """Paint the selection underneath the existing navigation buttons."""

    def __init__(self, rail):
        super().__init__(rail)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.target = None
        self.animation = QPropertyAnimation(self, b"geometry", self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.layout_sync = QTimer(self, interval=0, singleShot=True)
        self.layout_sync.timeout.connect(self.sync_geometry)
        rail.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.StyleChange, QEvent.Type.Show, QEvent.Type.Resize):
            self.layout_sync.start()
        return super().eventFilter(watched, event)

    def select(self, target):
        self.target = target
        self.sync_geometry(animate=True)

    def sync_geometry(self, animate=False):
        if self.target is None or not glass_enabled():
            self.animation.stop()
            self.hide()
            return
        destination = self.target.geometry()
        if animate and self.isVisible() and self.geometry() != destination:
            self.animation.stop()
            self.animation.setStartValue(self.geometry())
            self.animation.setEndValue(destination)
            self.animation.start()
        elif not animate or self.isHidden():
            self.animation.stop()
            self.setGeometry(destination)
        self.lower()
        self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        dark = self.palette().window().color().lightness() < 128
        colors = ("#527baf", "#304c71", "#203752") if dark else ("#a4c5ed", "#f9fdff", "#d7e9ff")
        border, top, bottom = colors
        painter.setPen(QPen(QColor(border)))
        painter.setBrush(vertical_gradient(rect, (0, top), (1, bottom)))
        painter.drawRoundedRect(rect, 10, 10)


class GlassSwitch(QCheckBox):
    """A visual switch with QCheckBox focus, keyboard and accessibility behavior."""

    def __init__(self, text):
        super().__init__(text)
        self.setProperty("glassSwitch", True)
        self.position = 0.
        self.motion = QVariantAnimation(self, duration=150)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self.set_position)
        self.toggled.connect(self.move_thumb)

    def set_position(self, value):
        self.position = value
        self.update()

    def move_thumb(self, checked):
        self.motion.stop()
        destination = float(checked)
        if glass_enabled() and self.isVisible() and self.position != destination:
            self.motion.setStartValue(self.position)
            self.motion.setEndValue(destination)
            self.motion.start()
        else:
            self.set_position(destination)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not glass_enabled():
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        indicator = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        track = QRectF(indicator).adjusted(.5, 1.5, -.5, -1.5)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(.53)
        dark = self.palette().window().color().lightness() < 128
        if self.isChecked():
            top, bottom, edge = ("#558ee1", "#275daf", "#73a6ee") if dark else ("#3581d1", "#1756aa", "#205a9c")
        else:
            top, bottom, edge = ("#1d2e44", "#2d425d", "#627c9d") if dark else ("#c6d7eb", "#ebf4fe", "#90a7c2")
        if self.hasFocus() or self.underMouse():
            edge = "#a5d2ff" if dark else "#2467ad"
        painter.setPen(QPen(QColor(edge)))
        painter.setBrush(vertical_gradient(track, (0, top), (1, bottom)))
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        diameter = track.height() - 5
        position = 1 - self.position if self.layoutDirection() == Qt.LayoutDirection.RightToLeft else self.position
        left = track.left() + 2.5 + position * (track.width() - diameter - 5)
        thumb = QRectF(left, track.top() + 2.5, diameter, diameter)
        painter.setPen(QPen(QColor("#486d99")))
        painter.setBrush(vertical_gradient(thumb, (0, "#ffffff"), (1, "#cfdef0")))
        painter.drawEllipse(thumb)
