"""Theme-aware frequency curve and its keyboard / touch targets."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QSlider, QWidget

from ..equalizer import FREQUENCIES

CENTER = Qt.AlignmentFlag.AlignCenter
MARGIN = 36


def number(value):
    return f"{value:+g}" if value else "0"


class Fader(QSlider):
    def __init__(self, name, limits, home, frequency=None):
        super().__init__(Qt.Orientation.Vertical if frequency else Qt.Orientation.Horizontal)
        self.setAccessibleName(name)
        self.setRange(*limits)
        self.setPageStep(2 if frequency else 10)
        self.setCursor(Qt.CursorShape.SizeVerCursor if frequency else Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{name} · 双击复位，方向键微调")
        self.home, self.frequency = home, frequency
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if frequency:
            self.setMinimumWidth(29)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setValue(home)

    def wheelEvent(self, event):
        event.ignore()

    def _seek(self, pos):
        if self.frequency:
            u = (self.height() - MARGIN - pos.y()) / (self.height() - 2*MARGIN)
        else:
            u = (pos.x() - 10) / max(1, self.width() - 20)
        self.setValue(round(self.minimum() + u * (self.maximum() - self.minimum())))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._seek(event.position())

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._seek(event.position())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(False)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(self.home)

    def level(self):
        return self.height()/2 - self.value() * (self.height() - 2*MARGIN) / 48

    def paintEvent(self, event):
        if not self.frequency:
            return super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = self.palette()
        accent = colors.link().color()
        active = self.isEnabled() and (self.hasFocus() or self.underMouse())
        w, h = self.width(), self.height()
        font = p.font()
        font.setPixelSize(12 if w >= 38 else 10)
        font.setBold(active)
        p.setFont(font)
        p.setPen(accent)
        p.drawText(QRectF(0, 0, w, 20), CENTER, number(self.value()/2))
        p.setPen(colors.placeholderText().color())
        hz = self.frequency
        p.drawText(QRectF(0, h - 20, w, 20), CENTER, str(hz) if hz < 1000 else f"{hz//1000}k")
        p.setPen(QPen(accent, 2))
        p.setBrush(accent if active else colors.base().color())
        radius = 8 if active else 6
        p.drawEllipse(QPointF(w/2, self.level()), radius, radius)


class Equalizer(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(210)
        row = QHBoxLayout(self)
        row.setContentsMargins(34, 0, 0, 0)
        row.setSpacing(0)
        self.bands = []
        for hz in FREQUENCIES:
            slider = Fader(f"{hz} Hz", (-24, 24), 0, hz)
            slider.valueChanged.connect(lambda _: self.update())
            row.addWidget(slider, 1)
            self.bands.append(slider)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = self.palette()
        font = p.font()
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(colors.placeholderText().color())
        p.drawText(QRectF(0, 0, 32, 20), CENTER, "dB")
        p.drawText(QRectF(0, self.height() - 20, 32, 20), CENTER, "Hz")
        for i in range(5):
            y = MARGIN + (self.height() - 2*MARGIN) * i / 4
            muted = colors.placeholderText().color()
            p.setPen(muted)
            p.drawText(QRectF(0, y - 9, 32, 18), CENTER, number(12 - i * 6))
            muted.setAlpha(130 if i == 2 else 56)
            p.setPen(QPen(muted, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(34, y), QPointF(self.width(), y))
        points = [QPointF(w.x() + w.width()/2, w.level()) for w in self.bands]
        path = QPainterPath(points[0])
        for a, b in zip(points, points[1:]):
            mid = (a.x() + b.x()) / 2
            path.cubicTo(mid, a.y(), mid, b.y(), b.x(), b.y())
        accent = colors.link().color()
        p.setPen(QPen(accent, 2.5))
        p.drawPath(path)
        path.lineTo(points[-1].x(), self.height() - MARGIN)
        path.lineTo(points[0].x(), self.height() - MARGIN)
        fade = QLinearGradient(0, MARGIN, 0, self.height() - MARGIN)
        fill = QColor(accent)
        fill.setAlpha(74)
        fade.setColorAt(0, fill)
        fill.setAlpha(0)
        fade.setColorAt(1, fill)
        p.fillPath(path, fade)


class Response(QWidget):
    """The combined filter response on a logarithmic scale, with an inspection cursor."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(195)
        self.setMouseTracking(True)
        self.setAccessibleName("频响预估，单位 dB")
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.index = None

    def set_profile(self, profile):
        self.plot = profile.response_plot()
        self.update()

    def _area(self):
        return QRectF(38, 30, self.width()-60, self.height()-58)

    def mouseMoveEvent(self, event):
        rect = self._area()
        pos = (event.position().x() - rect.left()) / rect.width()
        self.index = round(min(1, max(0, pos)) * (len(self.plot["values"])-1))
        self.update()

    mousePressEvent = mouseMoveEvent

    def leaveEvent(self, event):
        self.index = None
        self.update()

    def paintEvent(self, event):
        import math

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        colors = self.palette()
        accent = colors.link().color()
        muted = colors.placeholderText().color()
        grid = QColor(muted)
        grid.setAlpha(64)
        area = self._area()
        low, high, values = self.plot["low"], self.plot["high"], self.plot["values"]
        last = len(values) - 1

        def y(db):
            return area.top() + area.height() * (high - db) / (high - low)

        def point(i):
            return QPointF(area.left() + area.width()*i/last, y(values[i]))

        p.setPen(muted)
        p.drawText(QRectF(0, 0, 34, 19), CENTER, "dB")
        for db in range(low, high+1, 6):
            if db % 12 and high-low > 36 and db not in (low, high):
                continue
            p.setPen(QPen(muted if db == 0 else grid, 1))
            p.drawLine(QPointF(area.left(), y(db)), QPointF(area.right(), y(db)))
            p.setPen(muted)
            p.drawText(QRectF(0, y(db)-10, 34, 20), CENTER, number(db))
        for hz in (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000):
            x = area.left() + area.width()*math.log10(hz/20)/3
            p.setPen(grid)
            p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            p.setPen(muted)
            p.drawText(QRectF(x-22, area.bottom()+5, 44, 20), CENTER, str(hz) if hz < 1000 else f"{hz//1000}k")
        trace = QPainterPath(point(0))
        for i in range(1, last+1):
            trace.lineTo(point(i))
        p.setPen(QPen(accent, 2.5))
        p.drawPath(trace)
        trace.lineTo(area.right(), y(0))
        trace.lineTo(area.left(), y(0))
        fill = QColor(accent)
        fill.setAlpha(29)
        p.fillPath(trace, fill)
        i = self.index if self.index is not None else values.index(max(values))
        at = point(i)
        p.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(at.x(), area.top()), QPointF(at.x(), area.bottom()))
        p.setPen(QPen(accent, 2))
        p.setBrush(colors.base())
        p.drawEllipse(at, 5, 5)
        prefix = "峰值  " if self.index is None else ""
        hz = round(20 * 1000**(i/last))
        p.drawText(QRectF(area.left(), 0, area.width(), 20), Qt.AlignmentFlag.AlignRight,
                   f"{prefix}{hz} Hz    {values[i]:+.2f} dB")
