"""Native glass controls and navigation for the workbench."""

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QRectF, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QStyle, QStyleOptionButton, QWidget


def glass_enabled():
    app = QApplication.instance()
    return bool(app and app.property("evetechGlass"))


def vertical_gradient(rect, *stops):
    result = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for position, color in stops:
        result.setColorAt(position, QColor(color))
    return result


def blend(first, second, amount):
    first, second = QColor(first), QColor(second)
    part = 1 - amount
    return QColor.fromRgbF(first.redF() * part + second.redF() * amount,
                           first.greenF() * part + second.greenF() * amount,
                           first.blueF() * part + second.blueF() * amount)


class GlassNavigation(QWidget):
    """Draw a moving glass lens under a segmented control's selected button."""

    def __init__(self, rail):
        super().__init__(rail)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.target = None
        self.animation = QPropertyAnimation(self, b"geometry", self)
        self.animation.setDuration(220)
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
        rect = QRectF(self.rect()).adjusted(.75, .75, -.75, -1.5)
        radius = rect.height() / 2
        palette = self.palette()
        dark = palette.window().color().lightness() < 128
        surface = palette.button().color()
        shadow = QColor(0, 0, 0, 70 if dark else 23)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow)
        painter.drawRoundedRect(rect.translated(0, 1.15), radius, radius)
        rim = vertical_gradient(rect, (0, "#77ffffff"), (.45, "#22ffffff"), (1, "#32000000"))
        highlight = blend(surface, "#ffffff", .16 if dark else .70)
        underside = blend(surface, palette.highlight().color(), .56 if dark else .44)
        painter.setPen(QPen(QBrush(rim), 1))
        painter.setBrush(vertical_gradient(rect, (0, highlight), (.36, surface), (1, underside)))
        painter.drawRoundedRect(rect, radius, radius)
        inside = rect.adjusted(1, 1, -1, -1)
        sheen = vertical_gradient(inside, (0, "#6bffffff"), (.58, "#00ffffff"), (1, "#20ffffff"))
        painter.setPen(QPen(QBrush(sheen), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(inside, radius - 1, radius - 1)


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
        palette = self.palette()
        dark = palette.window().color().lightness() < 128
        accent = palette.link().color()
        on = accent.darker(137 if dark else 105)
        off = palette.alternateBase().color()
        base = blend(off, on, self.position)
        top = blend(base, "#ffffff", .11)
        bottom = blend(base, "#000000", .05)
        edge = blend(base, palette.windowText().color(), .20 if dark else .15)
        if self.hasFocus() or self.underMouse():
            edge = accent
        painter.setPen(QPen(QColor(edge)))
        painter.setBrush(vertical_gradient(track, (0, top), (1, bottom)))
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        diameter = track.height() - 5
        position = 1 - self.position if self.layoutDirection() == Qt.LayoutDirection.RightToLeft else self.position
        thumb_width = diameter + 5 * (4 * position * (1 - position))
        left = track.left() + 2.5 + position * (track.width() - thumb_width - 5)
        thumb = QRectF(left, track.top() + 2.5, thumb_width, diameter)
        rim = vertical_gradient(thumb, (0, "#eaffffff"), (1, "#52000000"))
        painter.setPen(QPen(QBrush(rim), 1))
        painter.setBrush(vertical_gradient(thumb, (0, "#ffffff"), (.48, "#f8f8fc"), (1, "#dbdce3")))
        painter.drawRoundedRect(thumb, diameter / 2, diameter / 2)


class GlassComboBox(QComboBox):
    def __init__(self):
        super().__init__()
        self.setProperty("glassArrow", True)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not glass_enabled():
            return
        x = 14 if self.layoutDirection() == Qt.LayoutDirection.RightToLeft else self.width() - 14
        y = self.height() / 2
        arrow = QPainterPath()
        arrow.moveTo(x - 3.5, y - 1.5)
        arrow.lineTo(x, y + 2)
        arrow.lineTo(x + 3.5, y - 1.5)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self.palette().windowText().color(), 1.15)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawPath(arrow)
