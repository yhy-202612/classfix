"""Prewarm the original sweep, then composite it over the complete client area."""

import json

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QObject, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import QLabel
from shiboken6 import isValid

from .jobs import run_job
from .web_controls import load_local_view


class SweepBridge(QObject):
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


def snapshot_url(image):
    # Only implicitly shared QImages leave the GUI thread. Keep small text sharp.
    if image.width() > 1920 or image.height() > 1440:
        image = image.scaled(1920, 1440, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "JPEG", 95):
        raise ValueError("Unable to encode theme snapshot")
    return "data:image/jpeg;base64," + bytes(buffer.data().toBase64()).decode("ascii")


class ThemeTransition(QObject):
    def __init__(self, window, path):
        super().__init__(window)
        self.window = window
        window.stack.currentChanged.connect(self.finish)
        self.root = window.centralWidget()
        self.path = path
        self.view = None
        self.active = False
        self.generation = 0
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(self.finish)

    def prepare(self):
        if self.active or not self.window.isVisible():
            return
        if self.view is None:
            self.view, self.bridge = load_local_view(self.window, self.path, "sweep", SweepBridge)
            if self.view is None:
                return
            self.ready = False
            self.bridge.available.connect(self._ready)
            self.bridge.prepared.connect(self.play)
            self.bridge.finished.connect(self.finish)
            self.view.page().renderProcessTerminated.connect(self.finish)
            self.view.page().setBackgroundColor(Qt.GlobalColor.transparent)
            self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.view.setGeometry(self.root.geometry())
            self.view.lower()
            self.view.show()
            self.window.installEventFilter(self)
        # Don't keep a second renderer alive after just browsing the palettes.
        self.timeout.start(30000)

    def _ready(self):
        self.ready = True
        self.send_scene()

    def start(self, point, apply_theme):
        if self.active or not self.window.isVisible():
            return False
        self.prepare()
        if self.view is None:
            return False
        self.active = True
        # Install only on the active WebEngine input widget, never on QApplication.
        self.input = self.window.pages["settings"][0].controls_view.focusProxy()
        if self.input is not None:
            self.input.installEventFilter(self)
        self.playing = False
        self.captured = False
        self.frames = {}
        self.origin = self.root.mapFromGlobal(point)
        if not self.root.rect().contains(self.origin):
            self.origin = self.root.rect().center()
        before = self.root.grab()
        self.cover = QLabel(self.window)
        self.cover.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.cover.setGeometry(self.root.geometry())
        self.cover.setPixmap(before)
        self.cover.show()
        self.cover.raise_()
        # Promote the transparent renderer over the old frame before decoding.
        # Chromium can use several compositor frames to supply the first texture.
        self.view.raise_()
        self.timeout.start(3500)
        self.encode("old", before)
        apply_theme()
        return True

    def painted(self):
        if self.active and not self.captured:
            self.captured = True
            self.encode("new", self.root.grab())

    def encode(self, name, pixmap):
        image = pixmap.toImage()
        generation = self.generation

        def encoded(data):
            if self.active and generation == self.generation:
                if not data:
                    self.finish()
                    return
                self.frames[name] = data
                self.send_scene()

        run_job(lambda: snapshot_url(image), encoded, lambda _: encoded(None))

    def send_scene(self):
        if not self.active or not self.ready:
            return
        # Start the lean as soon as the old frame is ready. Rendering and encoding the
        # new frame overlaps the lean, rather than delaying the start of the effect.
        if "old" in self.frames:
            payload = json.dumps([self.frames.pop("old"), self.origin.x(), self.origin.y()])
            self.view.page().runJavaScript("window.prepareScene(..." + payload + ")")
        if "new" in self.frames:
            payload = json.dumps(self.frames.pop("new"))
            self.view.page().runJavaScript("window.revealScene(" + payload + ")")

    def play(self):
        if not self.active or self.playing or self.sender() is not self.bridge:
            return
        self.playing = True
        self.timeout.start(8500)
        self.view.page().runJavaScript("window.playScene()")

    def finish(self, *_args):
        if self.view is None:
            return
        self.generation += 1
        self.window.removeEventFilter(self)
        self.timeout.stop()
        if self.active:
            self.active = False
            self.playing = False
            if self.input is not None and isValid(self.input):
                self.input.removeEventFilter(self)
            self.input = None
            self.cover.hide()
            self.cover.deleteLater()
            self.frames.clear()
        self.view.hide()
        self.view.deleteLater()
        self.view = None

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self.window and kind in (QEvent.Type.Hide, QEvent.Type.Resize):
            self.finish()
        elif self.active and kind in (QEvent.Type.MouseButtonPress, QEvent.Type.TouchBegin,
                                      QEvent.Type.KeyPress, QEvent.Type.Wheel):
            # A press immediately reaches the real control beneath the decorative overlay.
            self.finish()
        return False
