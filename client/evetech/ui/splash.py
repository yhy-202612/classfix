"""EveTech startup overlay with a time-based colour and opacity transition."""

from PySide6.QtCore import QElapsedTimer, QEvent, QEventLoop, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from .glass import blend


def _wordmark():
    font = QFont("Segoe UI")
    font.setPixelSize(106)
    font.setWeight(QFont.Weight.Bold)
    mark = QPainterPath()
    mark.addText(0, 0, font, "EveTech")
    center = mark.boundingRect().center()
    return mark.translated(-center.x(), -center.y())


def _ease(t):
    t = min(1., max(0., t))
    return t * t * (3 - 2 * t)


class StartupSplash(QWidget):
    finished = Signal()
    INTRO_MS = 340
    COLOUR_MS = 1000
    FADE_MS = 1400

    def __init__(self):
        super().__init__()
        self.mark = _wordmark()
        self.clock = QElapsedTimer()
        self.transition_start = None
        self.loaded = .04
        self.fade = 0.
        self.timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._tick)

    def begin(self, window):
        # The glass workspace contains native WebView2 child windows. An owned
        # top-level surface covers those too, without pinning it above other apps.
        self.setParent(window, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                       | Qt.WindowType.NoDropShadowWindowHint)
        self.setWindowTitle("EveTech")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        bounds = window.geometry()
        bounds.setSize(window.size().boundedTo(area.size() - QSize(32, 64)))
        bounds.moveCenter(area.center())
        window.setGeometry(bounds)
        self.setGeometry(bounds)
        self.clock.start()
        self.show()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        self.timer.start()

    def advance(self, fraction):
        # Page construction runs on the GUI thread. Repaint just this surface
        # between stages without dispatching input to a partially built window.
        self.loaded = fraction
        self.repaint()

    def ready(self):
        window = self.parentWidget()
        self.setGeometry(window.geometry())
        window.installEventFilter(self)
        self.raise_()
        self.transition_start = max(self.INTRO_MS, self.clock.elapsed())

    def eventFilter(self, window, event):
        if event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            self.setGeometry(window.geometry())
        elif event.type() == QEvent.Type.Hide:
            self.dismiss()
        elif event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            return True
        return False

    def _phase(self):
        if self.transition_start is None:
            return 0.
        return max(0., (self.clock.elapsed() - self.transition_start) / self.COLOUR_MS)

    def _tick(self):
        fade = (self._phase() - 1) * self.COLOUR_MS / self.FADE_MS
        if fade >= 1:
            self.dismiss()
            return
        if fade > 0:
            # Use one sample for both the red tint and the reveal underneath.
            self.fade = _ease(fade)
            self.setWindowOpacity(1 - self.fade)
        self.update()

    def dismiss(self):
        if self.timer.isActive() and self.transition_start is not None:
            self.timer.stop()
            self.parentWidget().removeEventFilter(self)
            self.hide()
            self.finished.emit()
            self.deleteLater()

    def mousePressEvent(self, event):
        self.dismiss()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        t = self._phase()
        # Pulse the whole background twice without blinking the lettering.
        violet = _ease(t / .35) - .48 * _ease((t - .35) / .20) + .42 * _ease((t - .55) / .30)
        colour = blend(blend("#e65a97", "#cb8fe5", violet), "#fa3258", self.fade)
        p = QPainter(self)
        p.fillRect(self.rect(), colour)
        p.translate(self.width() / 2, self.height() / 2)
        scale = min(self.width() / 800, self.height() / 464)
        p.scale(scale, scale)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(self.mark, Qt.GlobalColor.white)

        if t < 1:
            progress = self.loaded + (1 - self.loaded) * (1 - (1 - min(t / .9, 1)) ** 2)
            p.setOpacity((1 - .6 * _ease(t / .55)) * (1 - _ease((t - .88) / .12)))
            frame = QPainterPath()
            frame.addRect(QRectF(-233, 144, 466, 18))
            frame.addRect(QRectF(-231, 146, 462, 14))
            p.fillPath(frame, Qt.GlobalColor.white)
            p.fillRect(QRectF(-229, 148, 458 * progress, 10), Qt.GlobalColor.white)
        p.end()
