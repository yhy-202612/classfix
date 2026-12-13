"""Non-activating classroom prompts with explicit, local actions."""

import ctypes
import os
from collections import deque
from pathlib import Path
from time import monotonic, time

from PySide6.QtCore import (QObject, QEasingCurve, QRect, QRectF, QSize, QTimer,
                            Qt, QUrl, Signal, QVariantAnimation)
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QSlider,
                               QSizePolicy, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget)

from ..audio import read_system_volume, set_system_mute, set_system_volume
from ..memory_cleanup import CLEANUP_STEPS, CleanupStatus, optimize_system_memory
from ..performance import open_task_manager
from ..video_preview import PreviewError, prepare_player_file
from .glass import glass_enabled, vertical_gradient
from .jobs import run_job
from .player import launch_player
from .popup_stack import PopupStack
from .theme import classic_font
from .widgets import icon


class _OneLine(QLabel):
    """Keep full text for accessibility, including the extension of long media names."""

    def __init__(self, text, role):
        super().__init__(text)
        self.setObjectName(role)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def paintEvent(self, event):
        metrics = self.fontMetrics()
        if metrics.horizontalAdvance(self.text()) <= self.contentsRect().width():
            return super().paintEvent(event)
        text = metrics.elidedText(self.text(), Qt.TextElideMode.ElideMiddle, self.contentsRect().width())
        painter = QPainter(self)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(self.contentsRect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class CornerPopup(QWidget):
    WIDTH = 362
    TRACK = "#39393d"
    INK = "#f5f5f7"

    def __init__(self, app, height, stack=None):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                 Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.stack = stack if stack is not None else PopupStack(app)
        self._moving_screens = False
        self._strip_width = None
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.WIDTH, height)
        self.setObjectName("CornerPopup")
        self.setStyleSheet("""
            QWidget#CornerPopup { background: transparent; }
            QLabel, QPushButton { font-family: FONT; font-size: 13px; color: #f5f5f7; }
            QLabel { background: transparent; }
            QLabel#PopupTitle { font-size: 17px; font-weight: 600; }
            QLabel#PopupDetail { color: #bcbcc3; }
            QLabel#Readout { font-size: 19px; font-weight: 600; }
            QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
            QScrollBar:vertical { width: 5px; margin: 0; background: transparent; }
            QScrollBar::handle:vertical { background: #79797e; min-height: 12px; border-radius: 2px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QProgressBar#MemoryMeter { border: 0; background: transparent; }
            QPushButton { color: #f3f3f5; background: #2c2c30; border: 1px solid #414146;
                          border-radius: 8px; padding: 0 9px; min-height: 32px; font-weight: 400; }
            QPushButton:hover { background: #404045; border-color: #5b5b62; }
            QPushButton:pressed { background: #222226; }
            QPushButton#Primary { color: #161619; background: #f0f0f3; border-color: transparent;
                                  font-weight: 600; }
            QPushButton#Primary:hover { background: white; }
            QPushButton#Primary:pressed { background: #c4c4ca; }
            QPushButton:disabled, QPushButton#Primary:disabled { color: #939398; background: #29292c; }
            QPushButton#Close { padding: 0; background: transparent; border: 0; border-radius: 16px; }
            QPushButton#Close:hover { background: rgba(255,255,255,26); }
            QPushButton#Close:pressed { background: rgba(255,255,255,45); }
            QSlider::groove:horizontal { height: 6px; background: #414145; border-radius: 3px; }
            QSlider::sub-page:horizontal { background: #efeff2; border-radius: 3px; }
            QSlider::handle:horizontal { background: white; width: 18px; margin: -6px 0; border-radius: 9px; }
            QSlider::handle:horizontal:pressed { background: #cacacf; }
        """.replace("FONT", classic_font()))
        self.content = QVBoxLayout(self)
        self.content.setContentsMargins(22, 12, 15, 16)
        self.content.setSpacing(8)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        panel = QRectF(self._panel_rect())
        radius = 10 if glass_enabled() else 8
        for offset, alpha in ((2, 21), (1, 38)):
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(panel.adjusted(-offset, 0, offset, offset + 2), radius, radius)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        if glass_enabled():
            painter.setBrush(vertical_gradient(panel, (0, "#f4101013"), (1, "#f607070a")))
        else:
            painter.setBrush(QColor(9, 9, 11, 249))
        painter.drawRoundedRect(panel, radius, radius)
        if self._strip_width is not None:
            edge = self._edge_rect()
            clip = QPainterPath()
            clip.addRoundedRect(panel, radius, radius)
            painter.setClipPath(clip)
            painter.fillRect(edge, QColor(self.TRACK))
            painter.fillRect(QRectF(edge.x(), edge.y(), self._strip_width, edge.height()), QColor(self.INK))

    def _panel_rect(self):
        return self.rect().adjusted(3, 2, -3, -5)

    def _edge_rect(self):
        panel = self._panel_rect()
        return QRect(panel.left(), panel.bottom() - 4, panel.width(), 5)

    def header(self, symbol, title="", *, readout=None):
        line = QHBoxLayout()
        line.setSpacing(14)
        self.symbol = QLabel()
        self.symbol.setFixedSize(26, 26)
        self.set_symbol(symbol)
        line.addWidget(self.symbol)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.title = _OneLine(title, "PopupTitle")
        self.detail = _OneLine("", "PopupDetail")
        words.addWidget(self.title)
        words.addWidget(self.detail)
        line.addLayout(words, 1)
        line.setAlignment(words, Qt.AlignmentFlag.AlignVCenter)
        if readout is not None:
            readout.setObjectName("Readout")
            line.addWidget(readout)
        self.close_button = self.action("", self.request_close)
        self.close_button.setObjectName("Close")
        self.close_button.setIcon(icon("close", "#c0c0c6", 18))
        self.close_button.setIconSize(QSize(18, 18))
        self.close_button.setAccessibleName("关闭")
        self.close_button.setToolTip("关闭")
        self.close_button.setFixedSize(32, 32)
        line.addWidget(self.close_button)
        self.content.addLayout(line)

    def set_symbol(self, name):
        if self.symbol.property("symbol") != name:
            self.symbol.setProperty("symbol", name)
            self.symbol.setPixmap(icon(name, "#dadade", 26).pixmap(QSize(26, 26), 2.0))

    def action(self, text, slot, *, primary=False):
        button = QPushButton(text)
        if primary:
            button.setObjectName("Primary")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        return button

    def notes(self, label):
        label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.setWidget(label)
        self.content.addWidget(area, 1)
        return area

    def request_close(self):
        lane = self.stack.placements.get(self)
        if lane is None or not self.isVisible() or self.x() >= lane.geometry.right():
            self.close()
        else:
            self.stack.slide_out(self)

    def show_at(self, location=0):
        return self.stack.show(self, location)

    def show_without_activation(self):
        self.show()
        self.raise_()
        if hasattr(ctypes, "windll"):
            hwnd = int(self.winId())
            current = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, current | 0x08000000 | 0x00000080)
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0013)

    def description(self, text=""):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setObjectName("PopupDetail")
        label.setWordWrap(True)
        return label

    def hideEvent(self, event):
        super().hideEvent(event)
        if not self._moving_screens:
            self.stack.remove(self)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.stack.remove(self)


class TimedPopup(CornerPopup):
    def __init__(self, app, height, duration, stack):
        super().__init__(app, height, stack)
        self.countdown = QVariantAnimation(self)
        self.countdown.setStartValue(0.0)
        self.countdown.setEndValue(1.0)
        self.countdown.setDuration(duration)
        self.countdown.valueChanged.connect(self._paint_countdown)
        self.countdown.finished.connect(self.request_close)
        self._strip_width = 0.0

    def _paint_countdown(self, fraction):
        edge = self._edge_rect()
        width = edge.width() * fraction
        if width != self._strip_width:
            self._strip_width = width
            self.update(edge)

    def showEvent(self, event):
        super().showEvent(event)
        if self.countdown.state() == self.countdown.State.Paused:
            self.countdown.resume()
        else:
            self.countdown.start()

    def hideEvent(self, event):
        if self._moving_screens:
            if self.countdown.state() == self.countdown.State.Running:
                self.countdown.pause()
        else:
            self.countdown.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.countdown.stop()
        super().closeEvent(event)


def _abbreviate(text, length):
    text = " ".join(text.split())
    return text if len(text) <= length else text[:length - 1] + "…"


DEFAULT_POPUP_SECONDS = 12
POPUP_SECONDS_RANGE = (1, 60)


def popup_seconds(settings):
    try:
        value = int(settings.get("error_popup_seconds", DEFAULT_POPUP_SECONDS))
    except (TypeError, ValueError):
        return DEFAULT_POPUP_SECONDS
    low, high = POPUP_SECONDS_RANGE
    return value if low <= value <= high else DEFAULT_POPUP_SECONDS


class FormatPopup(TimedPopup):
    closed = Signal()
    shown = Signal()
    check_requested = Signal()
    DISPLAY_MS = DEFAULT_POPUP_SECONDS * 1000

    def __init__(self, app, stack=None, settings=None):
        super().__init__(app, 98, self.DISPLAY_MS, stack)
        self.settings = settings
        self.header("warning")
        self.recovery = self.description()
        self.recovery.setObjectName("PopupRecovery")
        self.recovery.hide()
        self.content.addWidget(self.recovery)
        self.powerpoint_error = self.description()
        self.original = self.notes(self.powerpoint_error)
        self.check_file = self.action("选择课件进一步检查…", self._check, primary=True)
        self.check_file.hide()
        self.content.addWidget(self.check_file)

    def _check(self):
        self.check_requested.emit()
        self.request_close()

    def showEvent(self, event):
        # Take the saved value when leaving the queue, never mid-countdown.
        if self.settings is not None and self.countdown.state() == self.countdown.State.Stopped:
            self.countdown.setDuration(popup_seconds(self.settings) * 1000)
        super().showEvent(event)
        self.shown.emit()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.countdown.state() == self.countdown.State.Running:
            self.countdown.pause()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if self.isVisible() and self.countdown.state() == self.countdown.State.Paused:
            self.countdown.resume()

    def notify_problem(self, problem, location=0):
        title = problem.category_title
        self.title.setText(f"{title} 第{problem.slide}页" if problem.slide > 0 else title)
        evidence = problem.detail or "未读取到本机检测详情"
        self.detail.setText(_abbreviate(evidence, 100))
        self.title.setToolTip(self.title.text())
        self.recovery.setText(problem.action)
        self.recovery.setVisible(bool(problem.action))
        self.check_file.setVisible(problem.open_failure)
        extra = bool(problem.powerpoint_error or problem.api_error)
        self.original.setVisible(extra)
        if problem.powerpoint_error:
            self.powerpoint_error.setText("PowerPoint 报错原文\n" + problem.powerpoint_error)
        elif problem.api_error:
            self.powerpoint_error.setText(f"PowerPoint 放映接口返回 {problem.api_error}")
        else:
            self.powerpoint_error.setText("PowerPoint 报错：未读取到")
        if extra:
            # Leave room for the title, the progress strip and up to four
            # lines of native text. Longer messages remain scrollable.
            self.powerpoint_error.ensurePolished()
            margins = self.content.contentsMargins()
            width = self.width() - margins.left() - margins.right() - 6
            line_height = self.powerpoint_error.fontMetrics().lineSpacing()
            height = self.powerpoint_error.heightForWidth(width)
            lines = max(2, min(4, (height + line_height - 1) // line_height))
            total = 92 + lines * line_height
            if problem.open_failure:
                # The layout hasn't received a geometry yet. Reserve whole
                # lines so the action button never covers a line of evidence.
                self.original.setFixedHeight(lines * line_height + 2)
            if problem.action:
                self.recovery.ensurePolished()
                total += self.recovery.heightForWidth(width) + self.content.spacing()
            if problem.open_failure:
                total += self.check_file.sizeHint().height() + self.content.spacing()
            self.setFixedHeight(total)
        else:
            self.setFixedHeight(98)
        self.detail.setToolTip(f"{evidence}\n完整内容见诊断记录" if extra else
                               f"{evidence}\n{self.powerpoint_error.text()}\n完整内容见诊断记录")
        return self.show_at(location)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.closed.emit()


class MediaAlerts(QObject):
    check_requested = Signal()

    def __init__(self, app, stack, settings=None):
        super().__init__(stack)
        self.settings = settings
        self.app = app
        self.stack = stack
        self._waiting = deque()
        self._pending = set()

    def notify_problem(self, problem, location):
        self._waiting.append((problem, location))
        return self._show_next()

    def _show_next(self):
        # Bound the number of widgets waiting to enter, not the number
        # already on screen. Long timeouts cannot block a newer report.
        if not self._waiting or len(self._pending) >= 6:
            return None
        problem, location = self._waiting.popleft()
        popup = FormatPopup(self.app, self.stack, self.settings)
        self._pending.add(popup)
        popup.check_requested.connect(self.check_requested)

        def release_slot():
            if popup in self._pending:
                self._pending.remove(popup)
                self._show_next()

        def finished():
            popup.deleteLater()
            release_slot()

        # Never enqueue a replacement in the middle of the stack's showEvent.
        popup.shown.connect(release_slot, Qt.ConnectionType.QueuedConnection)
        popup.closed.connect(finished, Qt.ConnectionType.SingleShotConnection)
        popup.notify_problem(problem, location)
        return popup


class VideoOfferPopup(CornerPopup):
    """Black corner card offering to play the video on the current slide."""

    play_requested = Signal()
    other_requested = Signal()
    dismissed = Signal()

    def __init__(self, app, stack=None):
        super().__init__(app, 122, stack)
        self.deck = None
        self.media = None
        self.header("video")
        row = QHBoxLayout()
        self.play_button = self.action("使用 EveTech 播放", lambda: self.play_requested.emit(), primary=True)
        self.other_button = self.action("其他播放器…", lambda: self.other_requested.emit())
        row.addWidget(self.play_button, 4)
        row.addWidget(self.other_button, 3)
        self.content.addLayout(row)

    def offer(self, slide, deck, media, location=0):
        self.deck = Path(deck)
        self.media = media
        prefix = f"第 {slide} 页" if slide > 0 else "当前页"
        self.title.setText(f"{prefix}有视频 · {media.name}")
        self.title.setToolTip(self.title.text())
        self.set_status("可在独立窗口中播放")
        self.set_ready(True)
        return self.show_at(location)

    def set_ready(self, ready):
        self.play_button.setEnabled(ready)
        self.other_button.setEnabled(ready)

    def set_status(self, text):
        self.detail.setText(text)
        self.detail.setToolTip(text)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.dismissed.emit()


class VideoOffers(QObject):
    """Resolves the slide's media and hands it to EveTech's player or another app."""

    def __init__(self, app, stack):
        super().__init__(stack)
        self.popup = VideoOfferPopup(app, stack)
        self.popup.play_requested.connect(lambda: self.open_video(use_player=True))
        self.popup.other_requested.connect(lambda: self.open_video(use_player=False))

    def offer(self, slide, deck, media, location=0):
        return self.popup.offer(slide, deck, media, location)

    def open_video(self, *, use_player):
        deck, media = self.popup.deck, self.popup.media
        if deck is None or media is None:
            return
        self.popup.set_ready(False)
        self.popup.set_status("正在准备视频…")

        def prepare():
            try:
                return prepare_player_file(deck, media), ""
            except PreviewError as error:
                return None, str(error)
            except OSError:
                return None, "无法读取课件里的视频。"

        def ready(result):
            path, error = result
            if path is None:
                self.popup.set_status(error)
                self.popup.set_ready(True)
                return
            try:
                if use_player:
                    launch_player(path)
                    self.popup.set_status(f"已用 EveTech 播放器打开：{media.name}")
                else:
                    if os.name == "nt":
                        os.startfile(str(path), "openas")
                    else:
                        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
                    self.popup.set_status(f"已选择其他播放器打开：{media.name}")
            except OSError as error:
                self.popup.set_status(f"无法打开视频：{error}")
            self.popup.set_ready(True)

        run_job(prepare, ready, lambda _name: ready((None, "无法准备此视频。")))


class AbsoluteSlider(QSlider):
    def _move_to(self, x):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        control = QStyle.ComplexControl.CC_Slider
        groove = style.subControlRect(control, option, QStyle.SubControl.SC_SliderGroove, self)
        handle = style.subControlRect(control, option, QStyle.SubControl.SC_SliderHandle, self)
        span = max(1, groove.width() - handle.width())
        position = max(0, min(span, round(x) - groove.left() - handle.width() // 2))
        value = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), position, span, option.upsideDown)
        self.setSliderPosition(value)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self.setSliderDown(True)
        self._move_to(event.position().x())
        event.accept()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._move_to(event.position().x())
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self._move_to(event.position().x())
            self.setSliderDown(False)
            event.accept()


class VolumePopup(CornerPopup):
    dismissed = Signal()

    def __init__(self, app, stack=None):
        super().__init__(app, 122, stack)
        self.muted = False
        self._volume = 0
        self._confirmed = (0, False)
        self._syncing = False
        self._busy = False
        self._writes = deque()
        self._write_timer = QTimer(self, interval=45, singleShot=True)
        self._write_timer.timeout.connect(self._flush_write)
        self._guidance = "点击或拖动调节系统音量"
        self.value = QLabel()
        self.header("audio", readout=self.value)
        self.slider = AbsoluteSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setSingleStep(2)
        self.slider.valueChanged.connect(self.change_volume)
        self.slider.sliderReleased.connect(self._flush_write)
        self.slider.setFixedHeight(34)
        self.slider.setAccessibleName("Windows 系统音量")
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute = self.action("取消静音", self.toggle_mute)
        self.mute.setFixedWidth(84)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.slider, 1)
        row.addWidget(self.mute)
        self.content.addLayout(row)

    def notify(self, slide, volume, muted, location=0):
        if not (self._busy or self._writes or self.slider.isSliderDown()):
            self._confirmed = (volume, muted)
            self._volume, self.muted = self._confirmed
            self._sync_controls()
        prefix = f"第{slide}页 · " if slide > 0 else ""
        self._guidance = f"{prefix}点击或拖动调节音量"
        self.detail.setText(self._guidance)
        self.show_at(location)

    def _sync_controls(self):
        self._syncing = True
        self.slider.setValue(self._volume)
        self._syncing = False
        self.value.setText(f"{self._volume}%")
        self.title.setText("Windows 已静音" if self.muted else "系统音量")
        self.set_symbol("muted" if self.muted or not self._volume else "audio")
        self.mute.setText("取消静音" if self.muted else "静音")

    def change_volume(self, value):
        if self._syncing:
            return
        self._volume = value
        if value > 0:
            self.muted = False
        self._sync_controls()
        self._queue_write("volume", value)

    def toggle_mute(self):
        self.muted = not self.muted
        self._sync_controls()
        self._queue_write("mute", self.muted)
        self._flush_write()

    def _queue_write(self, kind, value):
        self._writes = deque(item for item in self._writes if item[0] != kind)
        self._writes.append((kind, value))
        self.detail.setText(self._guidance)
        if not (self._busy or self._write_timer.isActive()):
            self._write_timer.start()

    def _flush_write(self):
        if self._busy or not self._writes:
            return
        self._write_timer.stop()
        self._busy = True
        kind, value = self._writes.popleft()

        def write():
            setter = set_system_volume if kind == "volume" else set_system_mute
            if setter(value):
                return True, None
            return False, read_system_volume()

        def finished(result):
            self._busy = False
            ok, actual = result
            volume, muted = self._confirmed
            if ok:
                self._confirmed = (value, muted and value == 0) if kind == "volume" else (volume, value)
            elif actual is not None and None not in actual:
                self._confirmed = actual
            if self._writes:
                self._write_timer.start()
                return
            if not ok:
                self._volume, self.muted = self._confirmed
                self._sync_controls()
                self.detail.setText("未能调整，请检查声音输出")

        run_job(write, finished, lambda _name: finished((False, None)))

    def request_close(self):
        self.dismiss(animated=True)

    def dismiss(self, *, animated=False):
        self._flush_write()
        self.dismissed.emit()
        if animated:
            super().request_close()
        else:
            self.close()


class _UsageMeter(QProgressBar):
    """Animate only the visual fill. The reported percentage always stays exact."""

    def __init__(self):
        super().__init__()
        self.setObjectName("MemoryMeter")
        self.setRange(0, 100)
        self.setTextVisible(False)
        self.setFixedHeight(6)
        self.setAccessibleName("系统内存占用率")
        self.level = 0.0
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(360)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self._frame)
        self.valueChanged.connect(self._target)

    def _frame(self, value):
        self.level = value
        self.update()

    def _target(self, value):
        self.motion.stop()
        if not self.isVisible():
            self._frame(float(value))
            return
        self.motion.setStartValue(self.level)
        self.motion.setEndValue(float(value))
        self.motion.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(CornerPopup.TRACK))
        p.drawRoundedRect(QRectF(self.rect()), 3, 3)
        p.setBrush(QColor(CornerPopup.INK))
        p.drawRoundedRect(QRectF(0, 0, self.width() * self.level / 100, self.height()), 3, 3)


class MemoryPopup(CornerPopup):
    def __init__(self, app, stack, snoozed_until="", store_snooze=None):
        super().__init__(app, 194, stack)
        try:
            self._snoozed_until = float(snoozed_until)
        except (TypeError, ValueError):
            self._snoozed_until = 0
        self._store_snooze = store_snooze
        self._next_notice = 0
        self._before_confirmation = None
        self.usage = QLabel()
        self.header("memory", "系统内存占用", readout=self.usage)
        self.reading = self.detail
        self.meter = _UsageMeter()
        self.content.addWidget(self.meter)
        self.detail = self.description()
        self.details = self.notes(self.detail)
        self.optimize = self.action("优化内存", self._optimize, primary=True)
        self.cancel_optimize = self.action("取消", self._cancel_optimization)
        self.cancel_optimize.hide()
        self.tasks = self.action("任务管理器", self._tasks)
        self.snooze_button = self.action("静默 1 小时", self.snooze)
        self.snooze_button.setAccessibleName("1 小时内不再提醒")
        actions = QHBoxLayout()
        actions.setSpacing(6)
        for button in (self.optimize, self.cancel_optimize, self.tasks, self.snooze_button):
            actions.addWidget(button, 1)
        self.content.addLayout(actions)

    def _message(self, text):
        self.detail.setText(text)
        self.details.verticalScrollBar().setValue(0)

    def notify(self, percent, available_mib, location=0):
        if self in self.stack.placements:
            return
        if monotonic() < self._next_notice or time() < self._snoozed_until or not self.optimize.isEnabled():
            return
        self.update_reading(percent, available_mib)
        self._message("建议先关闭不用的程序。\n优化内存需要 Windows 管理员授权。")
        self.show_at(location)

    def update_reading(self, percent, available_mib):
        self.meter.setValue(percent)
        self.usage.setText(f"{percent}%")
        self.reading.setText(f"可用 {available_mib} MiB" if available_mib is not None else "可用内存未读到")

    def update_if_open(self, percent, available_mib):
        if self in self.stack.placements:
            self.update_reading(percent, available_mib)

    def snooze(self):
        self._snoozed_until = time() + 3600
        if self._store_snooze is not None:
            self._store_snooze(self._snoozed_until)
        self.request_close()

    def closeEvent(self, event):
        self._cancel_optimization()
        if self in self.stack.placements:
            self._next_notice = monotonic() + 120
        super().closeEvent(event)

    def _cancel_optimization(self):
        if self._before_confirmation is None:
            return
        self._message(self._before_confirmation)
        self._before_confirmation = None
        self.optimize.setText("优化内存")
        self.cancel_optimize.hide()
        self.tasks.show()

    def _optimize(self):
        if self._before_confirmation is None:
            self._before_confirmation = self.detail.text()
            self._message("将回收整机工作集和缓存，包括前台程序，可能短时变慢。请在课前关闭 PowerPoint 后操作。")
            self.tasks.hide()
            self.optimize.setText("确认优化")
            self.cancel_optimize.show()
            return

        self._cancel_optimization()
        self.optimize.setEnabled(False)
        self._message("正在等待管理员授权或 Windows 完成内存优化…")

        def ready(result):
            self._message(self._optimization_summary(result))
            if result.after is not None:
                self.update_reading(result.after.percent, result.after.available_mib)
            self.optimize.setEnabled(True)

        def failed(_name):
            self._message("无法读取 Windows 内存优化结果。")
            self.optimize.setEnabled(True)

        run_job(optimize_system_memory, ready, failed)

    @staticmethod
    def _optimization_summary(result):
        before, after = result.before, result.after
        available = [f"{reading.available_mib} MiB" if reading else "尚未检测" for reading in (before, after)]
        usage = [f"{reading.percent}%" if reading else "尚未检测" for reading in (before, after)]
        lines = [f"可用内存 {' → '.join(available)}", f"系统占用 {' → '.join(usage)}"]
        for status, label in ((CleanupStatus.SUCCEEDED, "成功"),
                              (CleanupStatus.SKIPPED, "跳过"),
                              (CleanupStatus.FAILED, "失败")):
            names = [name for name, value in zip(CLEANUP_STEPS, result.steps) if value == status]
            if names:
                lines.append(f"{label}　{'、'.join(names)}")
        if result.message:
            lines.append(result.message)
        return "\n".join(lines)

    def _tasks(self):
        run_job(open_task_manager, lambda _result: None,
                lambda _name: self._message("未能打开 Windows 任务管理器。"))
