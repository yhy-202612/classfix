"""Browse a presentation's video references and play local media in EveTech."""

from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHeaderView, QSlider, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from ..pptx import read_deck
from ..video_preview import PreviewError, prepare_player_file, prepare_video
from .jobs import run_job
from .widgets import button, horizontal, label
from .window import enable_touch_scroll

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
except ImportError:
    QMediaPlayer = None


DECK_FILTER = "PowerPoint (*.pptx *.pptm *.ppsx *.ppsm *.potx *.potm)"
_SOURCE = {"embedded": "内嵌", "linked": "外部链接", "broken": "关系缺失"}


def _time(milliseconds):
    minutes, seconds = divmod(max(0, milliseconds) // 1000, 60)
    return f"{minutes}:{seconds:02}"


class VideoLibraryDialog(QDialog):
    def __init__(self, parent=None, deck_path=None, on_deck=None, on_open_player=None):
        super().__init__(parent)
        self.setWindowTitle("检索课件视频")
        self.resize(900, 730)
        self.deck_path = None
        self.references = []
        self.preview = None
        self.busy = False
        self.closing = False
        self.player = None
        self.on_deck = on_deck
        self.on_open_player = on_open_player

        layout = QVBoxLayout(self)
        row = horizontal()
        self.choose_button = button("选择课件…", self.choose, "primary")
        row.addWidget(self.choose_button)
        self.path_label = label("未选择课件", "muted")
        row.addWidget(self.path_label, 1)
        layout.addLayout(row)
        self.scan_status = label("支持内嵌视频及本地视频链接；不会打开网络链接或修改课件。", "muted")
        layout.addWidget(self.scan_status)

        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("课件视频清单")
        self.table.setHorizontalHeaderLabels(["页码", "视频文件", "来源", "状态"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setMinimumHeight(132)
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.table.cellDoubleClicked.connect(lambda _row, _col: self.play_selected())
        enable_touch_scroll(self.table)
        layout.addWidget(self.table, 1)

        row = horizontal()
        self.play_button = button("窗口内预览", self.play_selected, "primary")
        row.addWidget(self.play_button)
        self.player_button = button("用 EveTech 播放器打开", self.open_in_player)
        row.addWidget(self.player_button)
        self.play_status = label("", "muted")
        row.addWidget(self.play_status, 1)
        layout.addLayout(row)
        if QMediaPlayer is not None:
            self.video = QVideoWidget()
            self.video.setMinimumHeight(230)
            layout.addWidget(self.video, 2)
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.video)
            row = horizontal()
            self.pause_button = button("暂停", self.toggle_playback)
            self.stop_button = button("停止", self.stop_preview)
            row.addWidget(self.pause_button)
            row.addWidget(self.stop_button)
            self.seek = QSlider(Qt.Orientation.Horizontal)
            self.seek.setAccessibleName("播放进度")
            self.seek.setRange(0, 1000)
            self.seek.valueChanged.connect(self.seek_to)
            row.addWidget(self.seek, 1)
            self.clock = label("0:00 / 0:00", "small", False)
            row.addWidget(self.clock)
            layout.addLayout(row)
            self.player.positionChanged.connect(self.update_position)
            self.player.durationChanged.connect(self.update_position)
            self.player.seekableChanged.connect(self.update_actions)
            self.player.playbackStateChanged.connect(self.update_actions)
            self.player.mediaStatusChanged.connect(self.media_status_changed)
            self.player.errorOccurred.connect(self.playback_error)
        else:
            self.play_status.setText("当前运行环境缺少 Qt Multimedia，暂不能预览。")
        close = button("关闭", self.reject)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self.update_actions()
        if deck_path is not None:
            self.scan(Path(deck_path))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择 PowerPoint 课件", "", DECK_FILTER)
        if path:
            self.scan(Path(path))

    def set_busy(self, state):
        self.busy = state
        self.update_actions()

    def selected_video(self):
        row = self.table.currentRow()
        return self.references[row] if 0 <= row < len(self.references) else None

    def update_actions(self, *_):
        self.choose_button.setEnabled(not self.busy)
        media = self.selected_video()
        playable = bool(not self.busy and media is not None and media.availability == "present")
        self.play_button.setEnabled(bool(self.player is not None and playable))
        self.player_button.setEnabled(bool(playable and self.on_open_player is not None))
        if self.player is not None:
            active = self.preview is not None
            self.stop_button.setEnabled(active)
            self.pause_button.setEnabled(active)
            playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
            self.pause_button.setText("暂停" if playing else "继续")
            self.seek.setEnabled(active and self.player.isSeekable())

    def scan(self, path):
        if self.busy:
            return
        self.stop_preview()
        if self.player is not None:
            self.play_status.clear()
        self.deck_path = path
        self.references = []
        self.table.setRowCount(0)
        self.path_label.setText(path.name)
        self.path_label.setToolTip(str(path))
        self.scan_status.setText("正在读取课件视频…")
        self.set_busy(True)
        run_job(lambda: read_deck(path), self.scan_finished,
                lambda _name: self.scan_finished(None))
        if self.on_deck is not None:
            self.on_deck(path)

    def scan_finished(self, deck):
        if self.closing:
            return
        if deck is None:
            self.scan_status.setText("无法读取课件，请检查文件后重试。")
        else:
            self.references = deck.media
            self.scan_status.setText(deck.check.detail)
            self.table.setRowCount(len(self.references))
            for row, media in enumerate(self.references):
                for col, text in enumerate((str(media.slide), media.name, _SOURCE[media.location], media.state_text)):
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    self.table.setItem(row, col, item)
            if self.references:
                self.table.selectRow(0)
        self.set_busy(False)

    def play_selected(self):
        media = self.selected_video()
        if self.player is None or self.busy or media is None or media.availability != "present":
            return
        self.stop_preview()
        self.play_status.setText("正在准备视频…")
        path = self.deck_path
        self.set_busy(True)

        def prepare():
            try:
                return prepare_video(path, media), ""
            except PreviewError as error:
                return None, str(error)

        def ready(result):
            preview, error = result
            if self.closing:
                if preview is not None:
                    preview.close()
                return
            self.set_busy(False)
            if preview is None:
                self.play_status.setText(error)
                return
            self.preview = preview
            self.play_status.setText(f"正在打开：{media.name}")
            self.player.setSource(QUrl.fromLocalFile(str(preview.path)))
            self.player.play()
            self.update_actions()

        run_job(prepare, ready, lambda _name: ready((None, "无法准备此视频。")))

    def open_in_player(self):
        media = self.selected_video()
        if self.busy or media is None or media.availability != "present" or self.on_open_player is None:
            return
        path = self.deck_path
        self.play_status.setText("正在准备播放…")
        self.set_busy(True)

        def prepare():
            try:
                return prepare_player_file(path, media), ""
            except PreviewError as error:
                return None, str(error)

        def ready(result):
            target, error = result
            self.set_busy(False)
            if target is None:
                self.play_status.setText(error)
                return
            self.play_status.setText("已交给 EveTech 播放器。")
            self.on_open_player(target)

        run_job(prepare, ready, lambda _name: ready((None, "无法准备此视频。")))

    def media_status_changed(self, status):
        if self.preview is None:
            return
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.play_status.setText("播放结束。")
        elif status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            self.play_status.setText("已加载视频。")

    def playback_error(self, error, _detail):
        if self.preview is not None and error != QMediaPlayer.Error.NoError:
            self.play_status.setText("无法播放：文件可能损坏，或当前系统不支持此编码。")

    def update_position(self, *_):
        position, duration = self.player.position(), self.player.duration()
        if not self.seek.isSliderDown():
            with QSignalBlocker(self.seek):
                self.seek.setValue(round(position * 1000 / duration) if duration else 0)
        self.clock.setText(f"{_time(position)} / {_time(duration)}")

    def seek_to(self, value):
        self.player.setPosition(value * self.player.duration() // 1000)

    def toggle_playback(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.player.setPosition(0)
            self.player.play()

    def stop_preview(self):
        if self.preview is None:
            return
        preview, self.preview = self.preview, None
        self.player.stop()
        self.player.setSource(QUrl())  # Release the file before deleting its temporary directory.
        preview.close()
        self.play_status.clear()
        self.update_actions()

    def done(self, result):
        self.closing = True
        self.stop_preview()
        super().done(result)
