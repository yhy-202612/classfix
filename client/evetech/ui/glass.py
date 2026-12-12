"""Native glass controls and navigation for the workbench."""

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QRectF, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QFrame, QPushButton, QStackedWidget, QStyle, QStyleOptionButton, QWidget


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
        self.animation.setDuration(310)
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
        elif self.isHidden() or self.animation.endValue() != destination or self.animation.state() == QPropertyAnimation.State.Stopped:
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


class SlidingStack(QStackedWidget):
    """Animate a pair of adjacent surfaces. The destination stays live throughout."""

    def __init__(self):
        super().__init__()
        self.previous = None
        self.slide = QVariantAnimation(self, duration=330)
        self.slide.setStartValue(0.)
        self.slide.setEndValue(1.)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.slide.valueChanged.connect(self._position)
        self.slide.finished.connect(self._settle)
        self.direction = 1

    def present(self, target, direction):
        current = self.currentWidget()
        if current is target:
            return
        if not self.isVisible() or not glass_enabled() or current is None:
            self._settle()
            self.setCurrentWidget(target)
            return
        self._settle()
        self.direction = direction
        self.setCurrentWidget(target)
        # Native fallback only. Slide the two live viewports, never grab a
        # composited window (which would block the UI thread on a GPU readback).
        self.previous = current
        current.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        current.show()
        target.raise_()
        self._position(0.)
        self.slide.start()

    def _position(self, progress):
        offset = round((1 - progress) * self.width()) * self.direction
        self.currentWidget().move(offset, 0)
        if self.previous is not None:
            self.previous.move(offset - self.direction * self.width(), 0)

    def _settle(self):
        self.slide.stop()
        if self.currentWidget():
            self.currentWidget().move(0, 0)
        if self.previous is not None:
            old, self.previous = self.previous, None
            old.hide()
            old.move(0, 0)
            old.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

    def resizeEvent(self, event):
        self._settle()
        super().resizeEvent(event)

    def hideEvent(self, event):
        self._settle()
        super().hideEvent(event)


class GlassButton(QPushButton):
    """A focusable Qt button with a travelling highlight and elastic press."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setMouseTracking(True)
        self.light = 0.
        self.anchor = .5
        self.hover = QVariantAnimation(self)
        self.hover.valueChanged.connect(self._illuminate)
        self.press = QVariantAnimation(self)
        self.press.valueChanged.connect(self._compress)
        self.depth = 0.
        self.pressed.connect(lambda: self._press(True))
        self.released.connect(lambda: self._press(False))

    def _illuminate(self, value):
        self.light = value
        self.update()

    def _compress(self, value):
        self.depth = value
        self.update()

    def _press(self, down):
        if not glass_enabled():
            return
        self.press.stop()
        self.press.setDuration(90 if down else 290)
        self.press.setEasingCurve(QEasingCurve.Type.OutCubic if down else QEasingCurve.Type.OutBack)
        self.press.setStartValue(self.depth)
        self.press.setEndValue(float(down))
        self.press.start()

    def _hover(self, inside):
        if not glass_enabled():
            return
        self.hover.stop()
        self.hover.setDuration(150 if inside else 240)
        self.hover.setStartValue(self.light)
        self.hover.setEndValue(float(inside))
        self.hover.start()

    def enterEvent(self, event):
        self._hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover(False)
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        if glass_enabled():
            self.anchor = event.position().x() / max(1, self.width())
            self.update()
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        if not glass_enabled():
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QRectF(self.rect()).center()
        painter.translate(center)
        painter.scale(1 - self.depth * .037, 1 - self.depth * .085)
        painter.translate(-center)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)
        if not self.isEnabled():
            return
        role = self.property("role")
        discreet = role in ("segment", "nav", "link")
        if discreet and not self.light:
            return
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = min(18., bounds.height() / 2)
        path = QPainterPath()
        path.addRoundedRect(bounds, radius, radius)
        painter.setClipPath(path)
        if not discreet:
            rim = vertical_gradient(bounds, (0, "#84ffffff"), (.48, "#08ffffff"), (1, "#23000000"))
            painter.setPen(QPen(QBrush(rim), 1.6))
            painter.drawPath(path)
        if self.light:
            highlight = QRadialGradient(bounds.width() * self.anchor, 0, 62)
            highlight.setColorAt(0, QColor(255, 255, 255, int(55 * self.light)))
            highlight.setColorAt(1, QColor(255, 255, 255, 0))
            painter.fillPath(path, highlight)


class GlassPanel(QFrame):
    """Quiet edge lighting that also responds to the pointer over child widgets."""

    def __init__(self):
        super().__init__()
        self.setObjectName("Panel")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.focus_x = 0.
        self.glow = 0.
        self.fade = QVariantAnimation(self, duration=200)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(self._light)

    def _light(self, value):
        self.glow = value
        self.update()

    def event(self, event):
        kind = event.type()
        if kind in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave, QEvent.Type.HoverMove) and glass_enabled():
            if kind != QEvent.Type.HoverLeave:
                self.focus_x = event.position().x()
                self.update(0, 0, self.width(), 36)
            if kind != QEvent.Type.HoverMove:
                self.fade.stop()
                self.fade.setStartValue(self.glow)
                self.fade.setEndValue(float(kind == QEvent.Type.HoverEnter))
                self.fade.start()
        return super().event(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not glass_enabled():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        dark = self.palette().window().color().lightness() < 128
        rim = vertical_gradient(bounds, (0, "#34ffffff" if dark else "#eaffffff"),
                                (.48, "#00ffffff"), (1, "#13000000"))
        painter.setPen(QPen(QBrush(rim), 1.5))
        painter.drawRoundedRect(bounds, 20, 20)
        if self.glow:
            sheen = QRadialGradient(self.focus_x, -105, 140)
            tint = self.palette().link().color()
            tint.setAlphaF(.24 * self.glow)
            sheen.setColorAt(0, tint)
            tint.setAlpha(0)
            sheen.setColorAt(1, tint)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(sheen)
            painter.drawRoundedRect(bounds, 20, 20)
