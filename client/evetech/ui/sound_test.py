"""Sound test dialog: play a tone and visualise the speaker output level."""

from time import monotonic

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog, QProgressBar, QVBoxLayout

from ..sound_test import MUSIC_SECONDS, TONE_SECONDS, PeakMeter, TonePlayer, generate_tone, music_path, tone_path
from .widgets import button, horizontal, label

AUDIO_FILTER = "音频文件 (*.wav *.mp3 *.m4a *.aac *.flac *.ogg);;所有文件 (*)"


class SoundTestDialog(QDialog):
    def __init__(self, parent=None, player=None, peak_reader=None, clock=monotonic, duration=None):
        super().__init__(parent)
        self.setWindowTitle("声音测试")
        self.resize(560, 300)
        self.player = player if player is not None else TonePlayer(self)
        self.meter = None
        self.peak_reader = peak_reader
        self.clock = clock
        self.music_available = music_path() is not None
        self.duration = (MUSIC_SECONDS if self.music_available else TONE_SECONDS) if duration is None else duration
        self.started_at = 0.0
        self.max_peak = 0.0
        self.running = False
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.poll)
        self._wav = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(label("声音测试", "heading"))
        if self.music_available:
            description = ("播放一段测试音乐的开头片段，EveTech 会读取 Windows 报告的扬声器输出电平。"
                           "进度条是软件层面的音量，不是麦克风录音；实际响声仍需人耳确认。")
        else:
            description = ("播放一段测试音，EveTech 会读取 Windows 报告的扬声器输出电平。"
                           "进度条是软件层面的音量，不是麦克风录音；实际响声仍需人耳确认。")
        layout.addWidget(label(description, "muted"))
        self.level = QProgressBar()
        self.level.setAccessibleName("扬声器输出电平")
        self.level.setRange(0, 100)
        self.level.setValue(0)
        self.level.setFormat("输出电平 · %p%")
        layout.addWidget(self.level)
        self.peak_label = label("峰值：尚未开始", "small")
        layout.addWidget(self.peak_label)
        row = horizontal()
        self.play_button = button("播放测试音乐" if self.music_available else "播放测试音", self.start)
        row.addWidget(self.play_button)
        self.file_button = button("选择音频文件…", self.choose_file, "link")
        row.addWidget(self.file_button)
        self.stop_button = button("停止", self.stop)
        self.stop_button.setEnabled(False)
        row.addWidget(self.stop_button)
        row.addStretch()
        row.addWidget(button("关闭", self.reject))
        layout.addLayout(row)
        if self.music_available:
            self.status = label(f"点「播放测试音乐」开始，约 {int(MUSIC_SECONDS)} 秒后给出本机输出结论。", "muted")
        else:
            self.status = label(f"点「播放测试音」开始，约 {int(TONE_SECONDS)} 秒后给出本机输出结论。", "muted")
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.status)

    # ------------------------------------------------------------------ 播放
    def ensure_tone(self):
        path = tone_path()
        try:
            import wave
            with wave.open(str(path), "rb") as stream:
                enough = stream.getnframes() >= int(0.5 * TONE_SECONDS * stream.getframerate())
        except (OSError, EOFError):
            enough = False
        if not enough:
            return generate_tone(path)
        return path

    def start(self, path=None):
        if self.running:
            return False
        if self.peak_reader is None:
            self.meter = PeakMeter()
            self.peak_reader = self.meter.read
        if path is None:
            path = music_path()
            if path is None:
                try:
                    path = self.ensure_tone()
                except OSError:
                    self.status.setText("无法生成测试音文件，请检查临时目录是否可写。")
                    return False
        if not self.player.available:
            self.status.setText("当前环境无法播放音频（缺少 Qt Multimedia 或系统播放接口）。")
            return False
        self.max_peak = 0.0
        self.level.setValue(0)
        self.peak_label.setText("峰值：检测中…")
        self.status.setText("正在播放，请留意音箱并观察进度条…")
        self.running = True
        self.started_at = self.clock()
        self.play_button.setEnabled(False)
        self.file_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.player.play(path)
        self.timer.start()
        return True

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择用于测试的音频", "", AUDIO_FILTER)
        if path:
            self.start(path)

    def poll(self):
        if not self.running:
            return
        peak = self.peak_reader() if self.peak_reader is not None else None
        if peak is None:
            self.status.setText("无法读取扬声器电平（Core Audio 不可用），只能凭听觉判断。")
        else:
            self.max_peak = max(self.max_peak, peak)
            self.level.setValue(round(peak * 100))
            self.peak_label.setText(f"峰值：{round(self.max_peak * 100)}%")
        if self.clock() - self.started_at >= self.duration:
            self.finish()

    def finish(self):
        if not self.running:
            return
        self.running = False
        self.timer.stop()
        try:
            self.player.stop()
        except OSError:
            pass
        self.play_button.setEnabled(True)
        self.file_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.level.setValue(round(self.max_peak * 100))
        percent = round(self.max_peak * 100)
        if percent >= 5:
            self.status.setText(f"检测到扬声器输出（峰值 {percent}%）。软件层面已确认有音频输出，"
                                "实际响声仍需人耳确认。")
        elif percent >= 1:
            self.status.setText(f"输出很弱（峰值 {percent}%）。请检查系统音量、音箱音量和输出设备。")
        else:
            self.status.setText(f"未检测到明显输出（峰值 {percent}%）。"
                                "可能处于静音、音量为 0，或输出设备未连接。")

    def stop(self):
        if self.running:
            self.status.setText("已停止本次测试。")
            self.running = False
            self.timer.stop()
            try:
                self.player.stop()
            except OSError:
                pass
            self.play_button.setEnabled(True)
            self.file_button.setEnabled(True)
            self.stop_button.setEnabled(False)

    def closeEvent(self, event):
        self.stop()
        if self.meter is not None:
            self.meter.close()
            self.meter = None
        super().closeEvent(event)
