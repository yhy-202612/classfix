"""Standalone video player window and the helper that launches it."""

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMessageBox, QSlider,
                               QVBoxLayout, QWidget)

from .glass import GlassComboBox
from .widgets import button, label

PLAY_RATES = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
VIDEO_FILTER = ("视频文件 (*.mp4 *.m4v *.mov *.avi *.wmv *.mkv *.webm *.mpg *.mpeg *.ts *.m2ts "
                "*.flv *.3gp *.ogv);;所有文件 (*)")


def _time(milliseconds):
    minutes, seconds = divmod(max(0, milliseconds) // 1000, 60)
    return f"{minutes}:{seconds:02}"


def player_command(path, rate=1.0):
    """Arguments that start EveTech's player in its own process."""
    if getattr(sys, "frozen", False):
        command = [sys.executable]
    else:
        command = [sys.executable, str(Path(__file__).resolve().parents[2] / "main.py")]
    return command + ["--play-video", str(path), "--rate", str(rate)]


def launch_player(path, rate=1.0):
    """Start the player as a separate process so the main window never blocks."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    environment = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    options = {"env": environment, "close_fds": True}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(player_command(path, rate), **options)


class PlayerWindow(QWidget):
    def __init__(self, path, rate=1.0):
        super().__init__()
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        from PySide6.QtMultimediaWidgets import QVideoWidget

        self.path = Path(path)
        self.setWindowTitle(f"EveTech 播放器 · {self.path.name}")
        self.resize(960, 600)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget()
        self.player.setVideoOutput(self.video)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.video, 1)
        controls = QWidget()
        row = QHBoxLayout(controls)
        row.setContentsMargins(12, 8, 12, 10)
        self.play_button = button("暂停", self.toggle)
        self.stop_button = button("停止", self.stop)
        row.addWidget(self.play_button)
        row.addWidget(self.stop_button)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setAccessibleName("播放进度")
        self.seek.setRange(0, 1000)
        self.seek.valueChanged.connect(self.seek_to)
        row.addWidget(self.seek, 1)
        self.clock = label("0:00 / 0:00", "small", False)
        row.addWidget(self.clock)
        self.rate = GlassComboBox()
        self.rate.setAccessibleName("播放倍速")
        for value in PLAY_RATES:
            self.rate.addItem(f"{value:g}×", value)
        self.rate.setCurrentIndex(PLAY_RATES.index(float(rate)))
        self.rate.currentIndexChanged.connect(self.apply_rate)
        row.addWidget(self.rate)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setAccessibleName("音量")
        self.volume.setRange(0, 100)
        self.volume.setValue(100)
        self.volume.setFixedWidth(110)
        self.volume.valueChanged.connect(lambda value: self.audio.setVolume(value / 100.0))
        row.addWidget(self.volume)
        layout.addWidget(controls)

        self.player.positionChanged.connect(self.update_position)
        self.player.durationChanged.connect(self.update_position)
        self.player.playbackStateChanged.connect(self.update_state)
        self.player.errorOccurred.connect(self.report_error)
        self.player.setSource(QUrl.fromLocalFile(str(self.path)))
        self.player.setPlaybackRate(float(rate))
        self.player.play()

    def apply_rate(self):
        self.player.setPlaybackRate(float(self.rate.currentData()))

    def toggle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.player.setPosition(0)
            self.player.play()

    def stop(self):
        self.player.stop()
        self.player.setPosition(0)

    def seek_to(self, value):
        duration = self.player.duration()
        if duration > 0 and not self._programmatic:
            self.player.setPosition(value * duration // 1000)

    def update_position(self, *_):
        position, duration = self.player.position(), self.player.duration()
        if not self.seek.isSliderDown():
            self._programmatic = True
            try:
                self.seek.setValue(round(position * 1000 / duration) if duration else 0)
            finally:
                self._programmatic = False
        self.clock.setText(f"{_time(position)} / {_time(duration)}")

    def update_state(self, *_):
        from PySide6.QtMultimedia import QMediaPlayer
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText("暂停" if playing else "继续")

    def report_error(self, error, _detail):
        from PySide6.QtMultimedia import QMediaPlayer
        if error != QMediaPlayer.Error.NoError:
            QMessageBox.warning(self, "无法播放视频",
                                f"{self.path.name}\n\n文件可能损坏，或当前系统缺少所需解码器。")

    _programmatic = False


def run_player(path, rate=1.0):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("EveTech 播放器")
    app.setQuitOnLastWindowClosed(True)
    try:
        window = PlayerWindow(path, rate)
    except ImportError:
        QMessageBox.warning(None, "EveTech 播放器",
                            "当前运行环境缺少 Qt Multimedia 组件，无法使用内置播放器。\n"
                            "请改用 Windows 默认程序或「选择其他程序」打开视频。")
        return 3
    window.show()
    return app.exec()


def player_main(arguments):
    """Entry point for ``EveTech.exe --play-video <path> [--rate <speed>]``."""
    if len(arguments) < 1:
        return 2
    path = Path(arguments[0])
    rate = 1.0
    if len(arguments) >= 3 and arguments[1] == "--rate":
        try:
            rate = float(arguments[2])
        except ValueError:
            return 2
    if not path.is_file():
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.warning(None, "EveTech 播放器", f"找不到视频文件：\n{path}")
        return 1
    if rate not in PLAY_RATES:
        rate = 1.0
    return run_player(path, rate)
