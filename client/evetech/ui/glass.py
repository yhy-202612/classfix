"""Native glass controls and navigation for the workbench."""

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QRectF, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QStyle, QStyleOptionButton, QWidget


def glass_enabled():
    app = QApplication.instance()
    return bool(app and app.property("evetechGlass"))


def vertical_gradient(rect, *stops):
    result = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for position, color in stops:
        result.setColorAt(position, QColor(color))
    return result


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
        palette = self.palette()
        tint = palette.highlight().color()
        dark = palette.window().color().lightness() < 128
        border = tint.lighter(155) if dark else tint.darker(115)
        painter.setPen(QPen(border))
        painter.setBrush(vertical_gradient(rect, (0, tint.lighter(125)), (1, tint)))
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
            accent = self.palette().link().color()
            base = accent.darker(210 if dark else 110)
            top, bottom, edge = base.lighter(160), base, accent
        else:
            top, bottom, edge = ("#1d2e44", "#2d425d", "#627c9d") if dark else ("#c6d7eb", "#ebf4fe", "#90a7c2")
        if self.hasFocus() or self.underMouse():
            edge = self.palette().link().color()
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
