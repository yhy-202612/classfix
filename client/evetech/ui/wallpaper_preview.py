"""One muted in-app video preview at a time, independent of Lively."""
from threading import Event

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QMovie, QPixmap
from PySide6.QtWidgets import QDialog, QProgressBar, QStackedWidget, QVBoxLayout, QSizePolicy

from .. import wallpaper_online as online
from .jobs import run_job
from .widgets import button, horizontal, label


def apply_label(scene, downloaded):
    if isinstance(scene, online.Project) and not scene.repo:
        return "应用动图"
    return "应用" if downloaded else "下载并应用"


class InstallDialog(QDialog):
    progress = Signal(str, int, int)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("安装 Lively Wallpaper")
        self.setMinimumWidth(400)
        self.cancelled = Event()
        self.installing = False
        self.progress.connect(self.update_progress)
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        box.setSpacing(14)
        self.status = label("正在连接 GitHub…", "heading")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(9)
        self.amount = label("Lively Wallpaper 2.2.1.0", "muted")
        self.cancel = button("取消下载", self.reject)
        for item in (self.status, self.bar, self.amount, self.cancel):
            box.addWidget(item)

    def reject(self):
        if not self.installing:
            self.cancelled.set()
            self.cancel.setEnabled(False)
            self.status.setText("正在取消下载…")

    def update_progress(self, stage, count, total):
        if self.cancelled.is_set() and stage != "install":
            return
        if total:
            self.bar.setRange(0, total)
            self.bar.setValue(count)
        self.status.setText("正在下载 Lively Wallpaper")
        self.amount.setText(f"{count/1048576:.1f} / {total/1048576:.1f} MB   ·   {count*100//total}%"
                            if total else f"已下载 {count/1048576:.1f} MB")
        if stage == "verify":
            self.status.setText("正在校验安装包…")
        if stage == "install":
            self.installing = True
            self.status.setText("下载和校验已完成")
            self.amount.setText("请在 Lively 安装器中完成安装。")
            self.cancel.hide()


class SceneDialog(QDialog):
    progress = Signal(object, int, int)

    def __init__(self, page, scene):
        super().__init__(page.window())
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("EveTech · 动态壁纸")
        self.scene = scene
        self.movie = None
        self.project = isinstance(scene, online.Project)
        self.loop = self.project and not scene.repo
        self.pending_action = None
        self.page = page
        self.player = self.task = None
        self.progress.connect(self._progress)
        self.finished.connect(self._stop)
        box = QVBoxLayout(self)
        box.setSpacing(10)
        box.setContentsMargins(18, 16, 18, 16)
        row = horizontal()
        row.addWidget(label(scene.name, "heading"), 1)
        row.addWidget(label(scene.details, "muted"))
        box.addLayout(row)
        self.stage = QStackedWidget()
        self.stage.setMinimumSize(480, 270)
        self.poster = label("")
        self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        cover = QPixmap(str(scene.cover))
        if not cover.isNull():
            self.poster.setPixmap(cover.scaled(720, 405, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        self.stage.addWidget(self.poster)
        box.addWidget(self.stage, 1)
        self.status = label("", "muted")
        box.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        box.addWidget(self.bar)
        box.addWidget(label(scene.credit if self.project else f"影像 © {scene.credit}  ·  CC BY 4.0", "small"))
        row = horizontal(8)
        self.play = button("暂停", self.toggle)
        self.close_button = button("取消", self.reject)
        self.save = button("仅下载", lambda: self.fetch("save"))
        self.apply = button(apply_label(scene, scene.downloaded()), lambda: self.fetch("apply"), "primary")
        row.addWidget(self.play)
        row.addStretch()
        for control in (self.close_button, self.save, self.apply):
            row.addWidget(control)
        box.addLayout(row)
        self.resize(min(850, page.window().width() - 30), min(662, page.window().height() - 32))

    def _stop(self, *args):
        if self.movie:
            self.movie.stop()
        if self.task is not None:
            self.task.set()
            self.task = None
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())

    def _progress(self, task, count, total):
        if task is self.task:
            self.bar.setRange(0, total)
            self.bar.setValue(count)
            amount = f"{count / 1048576:.1f} MB"
            if total:
                amount += f" / {total / 1048576:.1f} MB   ·   {count * 100 // total}%"
            self.status.setText(self.operation + "   " + amount)

    def fetch(self, action):
        # The preview and the loop use identical bytes. Finish the running transfer
        # instead of starting a second download when Apply is pressed mid-preview.
        if self.loop and self.task is not None and self.apply.isVisible() and action != "preview":
            self.pending_action = action
            self.apply.hide()
            self.save.hide()
            self.operation = "下载动图"
            self.status.setText("下载完成后自动应用动图…" if action == "apply" else "正在保存动图…")
            return
        self._stop()
        self.pending_action = None
        self.task = task = Event()
        preview = action == "preview"
        self.stage.setCurrentWidget(self.poster)
        self.play.hide()
        self.save.setVisible(preview and not self.scene.downloaded())
        self.apply.setVisible(preview)
        self.bar.setValue(0)
        self.bar.show()
        self.close_button.setText("取消")
        self.operation = "加载预览" if preview else "下载壁纸"
        self.bar.setRange(0, 0)
        self.status.setText("正在校验本地壁纸…" if self.scene.downloaded() else self.operation + "…")

        def completed(path):
            if task.is_set() or task is not self.task or path is None:
                return
            self.task = None
            if self.pending_action:
                self.fetch(self.pending_action)
                return
            self.bar.hide()
            self.close_button.setText("关闭")
            if preview:
                self._preview(path)
                return
            self.accept()
            self.page.refresh_wallpapers()
            self.page.show_library("local")
            if action == "apply":
                self.page.run_wallpaper(lambda: online.apply(self.scene))
            else:
                self.page.wallpaper_status.setText(f"已保存「{self.scene.name}」，随时可在已下载中应用。")

        def failed(name):
            if task.is_set() or task is not self.task:
                return
            self.task = None
            self.bar.hide()
            self.status.setText("文件校验失败，未应用。请刷新后重试。" if name == "ValueError"
                                else "加载失败，请检查网络连接和可用磁盘空间。")
            self.close_button.setText("关闭")
            self.play.setText("重试")
            self.play.show()
            self.play.setProperty("retry", self.pending_action or action)

        run_job(lambda: online.obtain(self.scene, preview, task, lambda n, total: self.progress.emit(task, n, total)),
                completed, failed)

    def _preview(self, path):
        if self.project:
            self.movie = QMovie(str(path), parent=self)
            if not self.movie.isValid():
                self.stage.setCurrentWidget(self.poster)
                self.status.setText("预览动图不可用。")
                return
            self.play.setProperty("retry", None)
            self.play.setText("暂停")
            self.play.show()
            self.poster.setMovie(self.movie)
            self.movie.jumpToFrame(0)
            self.movie.setScaledSize(self.movie.currentImage().size().scaled(
                self.stage.size(), Qt.AspectRatioMode.KeepAspectRatio))
            self.movie.start()
            self.status.setText("官网 GIF · 应用后由 Lively 循环播放，分辨率与动图相同，不含交互。"
                                if self.loop else "项目自带动图预览 · 应用后由 Lively 实时渲染。")
            return
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

        if self.player is None:
            self.video = QVideoSink(self)
            self.video.videoFrameChanged.connect(self.draw_frame)
            self.player = QMediaPlayer(self)
            self.player.setVideoSink(self.video)
            # No audio output. A preview must never interrupt classroom audio.
            self.player.setLoops(QMediaPlayer.Loops.Infinite)
            self.player.errorOccurred.connect(self._play_error)
        self.status.setText("静音循环预览  ·  " + ("本地高清" if self.scene.downloaded() else "在线预览画质"))
        self.play.setProperty("retry", None)
        self.play.setText("暂停")
        self.play.show()
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def draw_frame(self, frame):
        if frame.isValid() and self.isVisible() and self.task is None:
            image = frame.toImage()
            if not image.isNull():
                self.poster.setPixmap(QPixmap.fromImage(image.scaled(
                    self.stage.size(), Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)))

    def _play_error(self, *_):
        if self.task is None:
            self.stage.setCurrentWidget(self.poster)
            self.status.setText("无法播放预览，请检查媒体组件。")
            self.play.hide()

    def toggle(self):
        if action := self.play.property("retry"):
            self.fetch(action)
        elif self.movie:
            playing = self.movie.state() == QMovie.MovieState.Running
            self.movie.setPaused(playing)
            self.play.setText("继续" if playing else "暂停")
        elif self.player.isPlaying():
            self.player.pause()
            self.play.setText("继续")
        else:
            self.player.play()
            self.play.setText("暂停")
