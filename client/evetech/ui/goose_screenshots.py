"""Session-bound screenshot drafts. Only small previews cross the local Goose pipe."""

from base64 import b64encode
from urllib.parse import urlsplit
from uuid import uuid4

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout

from ..ai import AIError, SCREENSHOT_COUNT_LIMIT, ask_screenshots, validate_config
from ..goose_api import chat_turns
from .jobs import run_job
from .screenshot import AnnotationCanvas, ASPECT, MAX_IMAGE_EDGE, SMOOTH, TOP_WINDOW, png_bytes
from .theme import apply_goose_theme


def thumbnail(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    # PNG avoids any dependency on a JPEG plugin in minimal builds.
    ok = image.scaled(132, 100, ASPECT, SMOOTH).save(buffer, "PNG")
    buffer.close()
    if not ok:
        raise AIError("无法生成缩略图")
    return b64encode(data).decode("ascii")


class Markup(QDialog):
    def __init__(self, image, number):
        super().__init__(None, Qt.WindowType.Window | TOP_WINDOW)
        self.setWindowTitle(f"Screenshot {number} · Draw to highlight")
        apply_goose_theme(self)
        layout = QVBoxLayout(self)
        self.canvas = AnnotationCanvas(image, self, english=True)
        layout.addWidget(self.canvas, 1)
        row = QHBoxLayout()
        for label, action in (("Undo", self.canvas.undo), ("Clear", self.canvas.clear),
                              ("Cancel", self.reject), ("Done", self.accept)):
            if label == "Cancel":
                row.addStretch()
            button = QPushButton(label)
            button.setAutoDefault(False)
            if label == "Done":
                button.setProperty("role", "primary")
            button.clicked.connect(action)
            row.addWidget(button)
        layout.addLayout(row)
        area = self.screen().availableGeometry()
        self.resize(min(900, area.width() - 40), min(560, area.height() - 60))


class GooseScreenshots:
    def __init__(self, send):
        self.send = send
        self.tool = None
        self.config = self.dialog = None
        self.session = self.pending = ""
        self.items = []

    def configure(self, config, packet):
        if self.config != config:
            self.config = config
            self.session = uuid4().hex if config else ""
            self.clear()
        if config:
            packet["ShotSession"] = self.session

    def clear(self):
        self.pending = ""
        self.items.clear()
        dialog, self.dialog = self.dialog, None
        if dialog is not None:
            dialog.reject()

    def _sync(self, resume=False, origin=None, error=""):
        self.send({"Action": "shots", "ShotSession": self.session, "Resume": resume,
                   "Thumbnails": [thumb for _, thumb in self.items], "Source": origin,
                   "Answer": error})

    def handle(self, event):
        if not self.session or event.get("session") != self.session:
            return
        kind = event.get("kind")
        if kind == "clear_shots":
            self.clear()
            return
        if kind == "cancel_shots":
            if self.pending == event.get("id"):
                self.pending = ""
                if self.dialog:
                    self.dialog.reject()
            return
        if self.pending or self.dialog:
            return
        index = event.get("index")
        valid = type(index) is int and 0 <= index < len(self.items)
        if kind == "remove_shot" and valid:
            del self.items[index]
            self._sync()
        elif kind == "circle_screen":
            session = self.session
            if valid:
                dialog = Markup(self.items[index][0], index + 1)
                self.dialog = dialog

                def edited(result):
                    dialog.deleteLater()
                    if self.dialog is not dialog or self.session != session:
                        return
                    self.dialog = None
                    image = dialog.canvas.composed_image() if result == QDialog.DialogCode.Accepted else None
                    self._attach(image, index=index)

                dialog.finished.connect(edited)
                dialog.show()
                dialog.activateWindow()
            elif index == -1 and self.tool and len(self.items) < SCREENSHOT_COUNT_LIMIT:
                def selected(image, picker):
                    if session != self.session:
                        return
                    origin = None
                    if picker:
                        r = picker.region
                        # Relative coordinates stay valid across Qt / WinForms DPI modes.
                        origin = [r.center().x() / picker.width(), r.center().y() / picker.height(),
                                  r.width() / picker.width(), r.height() / picker.height()]
                    self._attach(image, origin=origin)

                self.tool.start(english=True, on_region=selected)
            else:
                self._sync(resume=True)
        elif kind == "ask_shots" and self.items:
            self._ask(event)

    def _attach(self, image, *, index=None, origin=None):
        if image is not None:
            if max(image.width(), image.height()) > MAX_IMAGE_EDGE:
                image = image.scaled(MAX_IMAGE_EDGE, MAX_IMAGE_EDGE, ASPECT, SMOOTH)
            image = image.convertToFormat(QImage.Format.Format_RGB888)
            try:
                item = image, thumbnail(image)
            except AIError:
                self._sync(resume=True, error="Could not make a preview. Try again.")
                return
            if index is None:
                self.items.append(item)
            else:
                self.items[index] = item
        self._sync(resume=True, origin=origin)

    def _ask(self, event):
        turns = chat_turns(event)
        uid = event.get("id")
        if not turns or not isinstance(uid, str) or not 1 <= len(uid) <= 64:
            return
        config, session = self.config, self.session
        self.pending = uid

        def finish(ok, text):
            if self.pending == uid and self.session == session:
                self.pending = ""
                self.send({"Action": "chat_reply", "ApiSession": session, "ReplyId": uid,
                           "Answer": text[:32000], "Deliver": ok})

        try:
            validate_config(config)
            host = "local Ollama" if config.is_ollama else urlsplit(config.url).hostname
            if host == "api.deepseek.com" and not config.token:
                raise AIError("需要 API 密钥")
        except AIError:
            finish(False, "Check the model and key in AI settings.")
            return
        images = tuple(image for image, _ in self.items)
        if event.get("count") != len(images):
            finish(False, "The attachments changed. Try again.")
            return
        confirm = QMessageBox()
        confirm.setWindowFlag(TOP_WINDOW)
        apply_goose_theme(confirm)
        confirm.setWindowTitle("Confirm screenshot sharing")
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        confirm.setText(f"Send {len(images)} screenshot(s), your question and recent chat to {host} ({config.model})?")
        confirm.setInformativeText("Only the attached images will be shared. Check them for private information.")
        send = confirm.addButton("Send", QMessageBox.ButtonRole.AcceptRole)
        send.setProperty("role", "primary")
        confirm.setDefaultButton(confirm.addButton("Cancel", QMessageBox.ButtonRole.RejectRole))
        self.dialog = confirm

        def operation():
            try:
                pngs = [png_bytes(image) for image in images]
                if self.session != session or self.pending != uid:
                    return False, "Canceled."
                return True, ask_screenshots(config, turns[-1]["content"], pngs, turns[:-1])
            except AIError as error:
                return False, error.english or "Check the model, API settings or network."

        def confirmed(_result):
            confirm.deleteLater()
            if self.dialog is not confirm:
                return
            self.dialog = None
            if self.pending != uid or self.session != session:
                return
            if confirm.clickedButton() != send:
                finish(False, "Canceled. Your draft is still here.")
                return
            run_job(operation, lambda result: finish(*result), lambda _: finish(False, "Could not send. Try again."))

        confirm.finished.connect(confirmed)
        confirm.show()
        confirm.raise_()
        confirm.activateWindow()
