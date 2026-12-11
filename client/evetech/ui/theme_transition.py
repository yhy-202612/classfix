"""Play the upstream page sweep over snapshots of the EveTech window."""

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QObject, QPoint, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import QLabel

from .web_controls import load_local_view


class SweepBridge(QObject):
    scene = Signal(str, str, int, int)
    play = Signal()
    available = Signal()
    prepared = Signal()
    finished = Signal()

    @Slot()
    def ready(self):
        self.available.emit()

    @Slot()
    def loaded(self):
        self.prepared.emit()

    @Slot()
    def done(self):
        self.finished.emit()


def snapshot_url(pixmap):
    image = pixmap.scaled(1600, 1200, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation) if (
                              pixmap.width() > 1600 or pixmap.height() > 1200) else pixmap
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "JPEG", 92):
        return ""
    return "data:image/jpeg;base64," + bytes(buffer.data().toBase64()).decode("ascii")


class ThemeTransition(QObject):
    def __init__(self, window, path):
        super().__init__(window)
        self.window = window
        self.root = window.centralWidget()
        self.path = path
        self.view = None

    def start(self, point, apply_theme):
        if self.view is not None or not self.window.isVisible():
            return False
        before = self.root.grab()
        self.view, bridge = load_local_view(self.window, self.path, "sweep", SweepBridge)
        if self.view is None:
            return False
        area = self.root.geometry()
        self.view.setGeometry(area)
        self.cover = QLabel(self.window)
        self.cover.setGeometry(area)
        self.cover.setScaledContents(True)
        self.cover.setPixmap(before)
        self.cover.show()
        self.view.show()
        self.cover.raise_()
        self.origin = self.root.mapFromGlobal(point)
        if not self.root.rect().contains(self.origin):
            self.origin = QPoint(self.root.width() // 2, self.root.height() // 2)
        self.before = snapshot_url(before)
        self.after = ""
        self.bridge_ready = False
        self.bridge = bridge
        bridge.available.connect(self.ready)
        bridge.prepared.connect(self.play)
        bridge.finished.connect(self.finish)
        self.view.page().renderProcessTerminated.connect(self.finish)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.finish)
        self.timeout.start(15000)
        self.window.installEventFilter(self)
        apply_theme()
        QTimer.singleShot(80, self.capture_after)
        return True

    def capture_after(self):
        if self.view is not None:
            self.after = snapshot_url(self.root.grab())
            self.send_scene()

    def ready(self):
        self.bridge_ready = True
        self.send_scene()

    def send_scene(self):
        if self.view is not None and self.bridge_ready and self.before and self.after:
            self.bridge.scene.emit(self.before, self.after, self.origin.x(), self.origin.y())

    def play(self):
        if self.view is None:
            return
        self.view.show()
        self.view.raise_()
        self.cover.hide()
        self.timeout.start(20000)
        self.bridge.play.emit()

    def finish(self, *_args):
        if self.view is not None:
            self.window.removeEventFilter(self)
            self.timeout.stop()
            self.timeout.deleteLater()
            self.view.hide()
            self.view.deleteLater()
            self.cover.hide()
            self.cover.deleteLater()
            self.view = None
            self.before = self.after = ""

    def eventFilter(self, watched, event):
        if watched is self.window and event.type() in (QEvent.Type.Hide, QEvent.Type.Resize):
            self.finish()
        return super().eventFilter(watched, event)
