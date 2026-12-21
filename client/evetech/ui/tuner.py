"""Windows output tuning, optional microphone calibration and reversible global bypass."""

from dataclasses import replace
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QGridLayout, QMessageBox, QProgressDialog, QSizePolicy,
    QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from .. import apo, dsp
from ..calibrate import (CalibrationError, Cancelled, SAMPLE_RATE, analyze_calibration,
                         record_calibration)
from ..components import open_apo_installer
from ..equalizer import FREQUENCIES, PRESETS, Profile
from .glass import GlassComboBox, GlassSwitch
from .jobs import run_job
from .tuner_controls import Equalizer, Fader, Response, number
from .widgets import button, horizontal, label, panel


INSTALL = "点击下方「安装 Equalizer APO」，在 Windows 提示时确认管理员权限。\n\n"
HELP = """1. 在 Device Selector 或 Configurator 的播放设备中勾选要使用的扬声器，按提示重启电脑。
2. 在 Windows 声音设置中开启该设备的音频增强。回到这里点刷新，选择同一输出设备。
3. 先调低音箱音量，再点「应用到整机」。用 PPT 或浏览器实际播放核对效果。

配置在关闭 EveTech 后仍保留。独占输出、绕过系统增强的驱动或其他输出设备不受影响。声道平衡仅作用于双声道。"""

STATUS = {
    "registered": "已检测到此设备的 Equalizer APO 注册信息",
    "missing": "请在 APO 中勾选此设备",
    "disabled": "请开启 Windows 音频增强",
    "unknown": "设备接入状态未知",
}


def row(parent, *children):
    layout = horizontal()
    for child in children:
        if child is None:
            layout.addStretch()
        else:
            layout.addWidget(child)
    parent.addLayout(layout)
    return layout


class CalibrationThread(QThread):
    """Play test tones, record the microphone and analyse away the UI."""

    progress = Signal(int, int, int)
    result = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            samples = record_calibration(
                progress=lambda index, total, freq: self.progress.emit(index, total, freq),
                cancel=self.cancel_event, freqs=FREQUENCIES, sr=SAMPLE_RATE)
            if self.cancel_event.is_set():
                self.cancelled.emit()
                return
            gains = analyze_calibration(samples, SAMPLE_RATE, FREQUENCIES)
            if self.cancel_event.is_set():
                self.cancelled.emit()
                return
            self.result.emit(gains)
        except Cancelled:
            self.cancelled.emit()
        except (CalibrationError, ValueError) as error:
            self.failed.emit(str(error))
        except Exception as error:  # pragma: no cover - unexpected hardware failure
            self.failed.emit("校准失败：" + (str(error) or type(error).__name__))


class Tuner(QWidget):
    """One set of Qt controls, also exposed by the existing glass workspace."""

    def __init__(self):
        super().__init__()
        self.config = None
        self.problem = ""
        self.registration = "unknown"
        self.drafts = {}
        self.online = set()
        self.guid = None
        self.loading = False
        self.updating_master = False
        self.calibration_thread = None
        self.calibration_progress = None
        self.sync = QTimer(self, singleShot=True, interval=450)
        self.sync.timeout.connect(self._sync)
        self._layout()
        self.load(Profile(realtime=True))
        self.refresh()

    def _layout(self):
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(16)
        card, content = panel()
        body.addWidget(card)
        self.import_button = button("导入", self.import_profile, "link")
        row(content, label("整机音效", "heading", False), None, self.import_button,
            button("导出", self.export_profile, "link"), button("接入指南", self.guide, "link"))
        self.master = GlassSwitch("音效总开关")
        self.master.setAccessibleName("音效总开关")
        self.master.toggled.connect(self.toggle_master)
        self.master_status = label("", "small")
        row(content, self.master, None, self.master_status)
        self.devices = GlassComboBox()
        self.devices.setAccessibleName("播放设备")
        self.devices.setMinimumContentsLength(10)
        self.devices.setSizeAdjustPolicy(GlassComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.devices.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.devices.currentIndexChanged.connect(self.select)
        self.refresh_button = button("刷新", self.refresh)
        self.status = label("", "small")
        row(content, label("播放设备", "strong", False), self.devices, self.refresh_button).setStretch(1, 1)
        content.addWidget(self.status)
        self.realtime = GlassSwitch("实时增强")
        self.realtime.setAccessibleName("实时增强")
        self.realtime.toggled.connect(self._toggle_realtime)
        self.recommend = button("重置增强", self.reset_realtime, "link")
        row(content, self.realtime, None, self.recommend)
        self.enhancers = {}
        defaults = Profile()
        for key, title in (("depth", "低音质感"), ("clarity", "人声清晰"),
                           ("dynamics", "动态平衡")):
            slider = Fader(title, (0, 100), getattr(defaults, key))
            value = label("", "strong", False)
            value.setMinimumWidth(52)
            row(content, label(title, "strong", False), slider, value).setStretch(1, 1)
            self.enhancers[key] = (slider, value)
            slider.valueChanged.connect(self.changed)
        content.addWidget(label("双声道 · 补足低音谐波，突出咬字，平衡各频段强弱并限制峰值。", "small"))
        self.speaker = GlassSwitch("固定音色修正")
        self.speaker.setAccessibleName("固定音色修正")
        self.speaker.toggled.connect(self.changed)
        self.preset_box = GlassComboBox()
        self.preset_box.setAccessibleName("均衡器预设")
        self.preset_box.addItems([*PRESETS, "自定义"])
        self.preset_box.currentTextChanged.connect(self.preset)
        self.lock = GlassSwitch("锁定曲线")
        self.lock.toggled.connect(self._lock)
        self.flat = button("重置", lambda: self.preset("平直"), "link")
        self.calibrate_button = button("一键校准", self.calibrate)
        self.calibrate_button.setAccessibleName("一键校准")
        row(content, label("12 段均衡器", "strong", False), self.preset_box, None, self.lock,
            self.calibrate_button, self.flat)
        self.eq = Equalizer()
        content.addWidget(self.eq)
        content.addWidget(label("拖动圆点调整频段，双击单点归零。左右平衡仅影响双声道。", "small"))

        body.addWidget(self.speaker)
        controls = QGridLayout()
        controls.setSpacing(12)
        body.addLayout(controls)

        def control(index, name, limits, default, switch=None):
            frame, box = panel(15)
            controls.addWidget(frame, index//2, index%2)
            value = label("", "strong", False)
            row(box, switch or label(name, "strong", False), None, value)
            slider = Fader(name, limits, default)
            box.addWidget(slider)
            return slider, value

        self.warmth, self.warmth_value = control(0, "低中频厚度", (-6, 10), 6)
        self.presence, self.presence_value = control(1, "中频明亮度", (-6, 8), 3)
        self.bass_on = GlassSwitch("低音增强")
        self.bass, self.bass_value = control(2, "低音增强", (0, 150), 40, self.bass_on)
        self.balance, self.pan_value = control(3, "左右平衡", (-100, 100), 0)
        controls.setColumnStretch(0, 1)
        controls.setColumnStretch(1, 1)

        frame, footer = panel()
        body.addWidget(frame)
        self.protect = GlassSwitch("自动预留余量")
        self.gain = Fader("前级增益", (-200, 120), 0)
        self.gain_value = label("", "strong", False)
        row(footer, label("前级增益", "strong", False), self.gain_value, None, self.protect)
        footer.addWidget(self.gain)
        self.gain_info = label("", "small")
        footer.addWidget(self.gain_info)
        row(footer, label("频响预估", "heading", False), None,
            label("20 Hz – 20 kHz  ·  48 kHz  ·  平衡前", "small", False))
        self.response = Response()
        footer.addWidget(self.response)
        footer.addWidget(label("仅显示静态滤波和前级增益。实时增强随声音变化，不计入曲线。", "small"))
        self.note = label("", "muted")
        footer.addWidget(self.note)
        self.stop = button("停止同步", self.stop_sync)
        self.stop.hide()
        self.remove = button("恢复原设置", self.restore)
        self.apply_button = button("应用到整机", self.apply, "primary")
        row(footer, self.remove, None, self.stop, self.apply_button)
        for slider in [*self.eq.bands, self.bass, self.balance, self.gain, self.warmth, self.presence]:
            slider.valueChanged.connect(self.changed)
        self.protect.toggled.connect(self.protection)
        self.bass_on.toggled.connect(self.changed)

    def _lock(self, locked):
        for w in (self.eq, self.flat, self.import_button, self.preset_box, self.calibrate_button, self.recommend):
            w.setEnabled(not locked)

    def profile(self):
        return Profile(tuple(w.value()/2 for w in self.eq.bands), self.bass_on.isChecked(),
                       self.bass.value()/10, self.balance.value(),
                       self.gain.value()/10, self.protect.isChecked(), self.speaker.isChecked(),
                       self.warmth.value()/2, self.presence.value()/2,
                       realtime=self.realtime.isChecked(),
                       **{name: slider.value() for name, (slider, _) in self.enhancers.items()})

    def load(self, profile):
        self.loading = True
        for fader, value in zip(self.eq.bands, profile.bands):
            fader.setValue(round(value * 2))
        self.realtime.setChecked(profile.realtime)
        for name, (slider, _) in self.enhancers.items():
            slider.setValue(getattr(profile, name))
        self.speaker.setChecked(profile.speaker)
        self.warmth.setValue(round(profile.warmth * 2))
        self.presence.setValue(round(profile.presence * 2))
        self.bass_on.setChecked(profile.bass_on)
        self.bass.setValue(round(profile.bass*10))
        self.balance.setValue(int(profile.balance))
        self.protect.setChecked(profile.protect)
        self.gain.setValue(round(profile.gain*10))
        self.loading = False
        self.changed()

    def _toggle_realtime(self):
        if not self.loading:
            # A new component always needs an explicit application, even
            # when the EQ sliders have been set to synchronise live.
            self.stop_sync()
            self.changed()

    def reset_realtime(self):
        self.stop_sync()
        self.load(replace(self.profile(), realtime=True, **{
            name: slider.home for name, (slider, _) in self.enhancers.items()}))
        self.note.setText("已恢复增强参数，其他调节保持不变。点「应用到整机」生效。")

    def preset(self, name):
        if name not in PRESETS:
            self.changed()
            return
        self.loading = True
        for fader, value in zip(self.eq.bands, PRESETS[name]):
            fader.setValue(value * 2)
        self.loading = False
        self.changed()

    def protection(self, enabled):
        self.gain.setMaximum(0 if enabled else 120)
        self.changed()

    def changed(self):
        if self.loading:
            return
        profile = self.profile()
        title = next((name for name, bands in PRESETS.items() if bands == profile.bands), "自定义")
        self.preset_box.blockSignals(True)
        self.preset_box.setCurrentText(title)
        self.preset_box.blockSignals(False)
        for slider, display, value in ((self.warmth, self.warmth_value, profile.warmth),
                                       (self.presence, self.presence_value, profile.presence)):
            slider.setEnabled(profile.speaker)
            display.setText(f"{number(value)} dB" if profile.speaker else "关闭")
        for name, (slider, display) in self.enhancers.items():
            slider.setEnabled(profile.realtime)
            display.setText(f"{getattr(profile, name)}%" if profile.realtime else "关闭")
        self.bass.setEnabled(profile.bass_on)
        self.bass_value.setText(f"+{profile.bass:.1f} dB" if profile.bass_on else "关闭")
        side = "左" if profile.balance < 0 else "右"
        self.pan_value.setText(f"{side} {abs(profile.balance)}%" if profile.balance else "居中")
        self.response.set_profile(profile)
        self.gain_value.setText(f"{number(profile.gain)} dB")
        level = f"合计增益 {profile.preamp:g} dB"
        if profile.protect:
            description = f"根据当前曲线预留 {profile.headroom:g} dB，降低削波风险"
        elif profile.preamp + profile.headroom > 0:
            description = "可能出现削波失真，建议降低增益或开启自动预留"
        else:
            description = "手动增益"
        self.gain_info.setText(level + "    ·    " + description)
        self._status()
        if not self.stop.isHidden():
            if not profile.protect:
                self.stop_sync()
            else:
                self.sync.start()

    def refresh(self):
        self.stop_sync()
        if self.guid and self.saved() != self.profile():
            self.drafts[self.guid] = self.profile()
        self.master.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.devices.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.remove.setEnabled(False)
        self.status.setText("正在检测…")
        run_job(apo.outputs, self._populate, lambda _: self._populate([]))

    def _populate(self, devices):
        if not isValid(self):
            return
        previous = self.guid
        self.config = None
        self.problem = ""
        try:
            path = apo.config_file()
            if path:
                self.config = apo.Config.open(path)
        except (OSError, ValueError) as error:
            self.problem = str(error)
        self.devices.blockSignals(True)
        self.devices.clear()
        for device in devices:
            name = device.name + ("  ·  默认" if device.default else "")
            self.devices.addItem(name, device.guid)
        # Allow undo even after a monitor or a USB speaker has been unplugged.
        if self.config:
            for guid in self.config.profiles:
                if self.devices.findData(guid) < 0:
                    self.devices.addItem(f"离线设备  ·  {guid}", guid)
        if not self.devices.count():
            self.devices.addItem("未检测到可用的播放设备", None)
        self.online = {device.guid for device in devices}
        self.devices.setCurrentIndex(max(0, self.devices.findData(previous)))
        self.devices.blockSignals(False)
        self.refresh_button.setEnabled(True)
        self.devices.setEnabled(bool(self.devices.currentData()))
        self.select()

    def select(self):
        self.stop_sync()
        if self.guid and self.guid != self.devices.currentData():
            self.drafts[self.guid] = self.profile()
        self.guid = self.devices.currentData()
        self.devices.setToolTip(self.devices.currentText())
        self.registration = apo.device_status(self.guid) if self.guid and self.config else "unknown"
        if self.problem:
            state = "无法读取 APO 配置"
        elif not self.config:
            state = "未检测到 Equalizer APO"
        elif self.guid not in self.online:
            state = "设备未连接"
        else:
            state = STATUS[self.registration]
        self.status.setText(state)
        self.apply_button.setText("接入整机" if not self.config and not self.problem else "应用到整机")
        self.status.setToolTip(self.problem or state)
        self.status.setProperty("status", "ok" if self.registration == "registered" else "warning")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        draft = self.drafts.pop(self.guid, None)
        self.load(draft or self.saved() or Profile(realtime=True))

    def saved(self):
        return self.config.profiles.get(self.guid) if self.config else None

    def toggle_master(self, enabled):
        if self.updating_master:
            return
        self.stop_sync()
        if not self.config or not self.config.profiles:
            if enabled:
                self.apply()
        elif enabled == self.config.paused:
            action = "重新开启" if enabled else "关闭"
            notice = (f"{action}全部 {len(self.config.profiles)} 台已配置设备的 EveTech 音效？"
                      "请先调低音量。保留各设备已保存的参数，未应用的调节仍是草稿。")
            if enabled and any(p.realtime for p in self.config.profiles.values()):
                notice += "\n将校验并在需要时安装实时音效组件，Windows 可能请求管理员确认。"
            answer = QMessageBox.question(self, "音效总开关", notice,
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                          QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                self._write(None, enabled=enabled)
        self._status()

    def _status(self):
        if not self.refresh_button.isEnabled():
            return
        active = self.saved()
        self.remove.setEnabled(active is not None)
        count = len(self.config.profiles) if self.config else 0
        paused = bool(self.config and self.config.paused)
        can_edit = self.calibration_progress is None
        self.updating_master = True
        try:
            self.master.setChecked(bool(count and not paused))
        finally:
            self.updating_master = False
        self.master.setEnabled(can_edit and not self.problem and bool(count or self.guid))
        if not count:
            summary = "尚未应用"
        elif paused:
            summary = f"已关闭 · 保留 {count} 台设备配置"
        else:
            summary = f"已开启 · {count} 台设备" + (" · 当前设备未配置" if not active else "")
        self.master_status.setText(summary if not self.problem else "状态未知")
        self.apply_button.setEnabled(can_edit and not paused and self.stop.isHidden()
                                     and not (self.config and self.guid not in self.online))
        if self.problem:
            message = "配置不可用，点「应用到整机」查看原因。"
        elif not self.config:
            message = "当前仅编辑配置，接入 Equalizer APO 后可应用到整机。"
        elif paused:
            message = "总开关已关闭。重新开启将恢复上次保存的音效，再点「应用到整机」可写入当前草稿。"
        elif self.guid not in self.online:
            message = "请连接播放设备后刷新。"
        elif self.registration in ("missing", "disabled"):
            message = "设备尚未接入，点「接入指南」查看设置步骤。"
        elif not self.stop.isHidden():
            message = "正在同步此设备，收起面板后保留最后一次写入。"
        elif active == self.profile():
            message = "配置已写入，请用 PPT 或浏览器核对实际效果。"
        elif active:
            message = "更改尚未应用，设备仍使用上次写入的配置。"
        else:
            message = "应用后影响通过此设备播放的 PPT、浏览器等系统声音。"
        self.note.setText(message)

    def guide(self):
        box = QMessageBox(self)
        box.setWindowTitle("接入整机音效")
        box.setText("将 Equalizer APO 接入播放设备")
        box.setInformativeText(HELP if self.config else INSTALL + HELP)
        install = None
        if not self.config:
            install = box.addButton("安装 Equalizer APO", QMessageBox.ButtonRole.ActionRole)
        link = box.addButton("打开官方下载页", QMessageBox.ButtonRole.ActionRole)
        box.addButton("关闭", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if install is not None and box.clickedButton() is install:
            try:
                open_apo_installer()
            except OSError as error:
                QMessageBox.warning(self, "无法启动安装程序", str(error))
        elif box.clickedButton() is link:
            QDesktopServices.openUrl(QUrl("https://sourceforge.net/projects/equalizerapo/"))

    def apply(self):
        if self.calibration_thread is not None or (self.config and self.config.paused):
            return
        if self.problem:
            QMessageBox.warning(self, "配置不可用", self.problem)
            return
        if not self.config or self.registration in ("missing", "disabled"):
            self.guide()
            return
        if self.guid not in self.online:
            QMessageBox.information(self, "未找到输出", "请连接要调节的设备并刷新。")
            return
        profile = self.profile()
        box = QMessageBox(self)
        box.setWindowTitle("确认应用整机音效")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"修改 {self.devices.currentText()} 的整机音效？")
        notice = f"前级增益 {profile.preamp:g} dB。请先调低音量。此设置对使用该设备的其他用户也生效。"
        if profile.realtime:
            notice += "\n仅双声道启用实时增强。首次使用将复制音效组件到 APO 插件目录，Windows 可能请求管理员确认。"
        if self.registration == "unknown":
            notice += "\n无法确认 APO 已接入该设备，写入后可能不生效。"
        if not profile.protect:
            notice += "\n自动预留已关闭，较高增益可能导致失真或突然变响。"
        box.setInformativeText(notice + f"\n\n写入 {self.config.path}\n首次写入时保留 config.evetech.bak。")
        live = QCheckBox("本次持续同步调节，收起面板或切换设备时停止")
        if profile.protect:
            box.setCheckBox(live)
        ok = box.addButton("确认应用", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton("取消", QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is ok and self._write(profile) and live.isChecked():
            self.stop.show()
            self._status()

    def stop_sync(self):
        self.sync.stop()
        self.stop.hide()
        self._status()

    def _sync(self):
        if self.stop.isHidden() or self.isHidden() or not self.window().isVisible():
            return
        if any(f.isSliderDown() for f in self.findChildren(Fader)):
            self.sync.start()
            return
        current = self.profile()
        if self.config and not self.config.paused and current.protect and self.saved() != current:
            self._write(current)

    # ------------------------------------------------------------ 一键校准
    def calibrate(self):
        if self.calibration_thread is not None or self.lock.isChecked():
            return
        box = QMessageBox(self)
        box.setWindowTitle("一键校准")
        box.setIcon(QMessageBox.Icon.Information)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("把电脑音量调到平时使用的大小，环境尽量安静，麦克风对着电脑，约 40 秒。")
        box.setInformativeText("将依次播放 12 个频点的测试音并录音，自动写入均衡器。"
                               "取消或失败不会修改当前参数；校准后仍需点「应用到整机」才会生效。")
        start = box.addButton("开始校准", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() is not start:
            return
        self.stop_sync()
        self.calibration_progress = QProgressDialog(
            "正在准备麦克风…", "取消", 0, len(FREQUENCIES), self)
        self.calibration_progress.setWindowTitle("一键校准")
        self.calibration_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.calibration_progress.setMinimumDuration(0)
        self.calibration_progress.setAutoClose(False)
        self.calibration_progress.setAutoReset(False)
        self.calibration_progress.setValue(0)
        self.calibration_progress.canceled.connect(self._cancel_calibration)
        self.master.setEnabled(False)
        self.calibrate_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        thread = CalibrationThread(self)
        self.calibration_thread = thread
        thread.progress.connect(self._calibration_progress)
        thread.result.connect(self._calibration_done)
        thread.failed.connect(self._calibration_failed)
        thread.cancelled.connect(self._calibration_cancelled)
        thread.finished.connect(self._calibration_thread_finished)
        self.calibration_progress.show()
        thread.start()

    def _calibration_progress(self, index, total, freq):
        if self.calibration_progress is not None:
            self.calibration_progress.setRange(0, total)
            self.calibration_progress.setValue(index)
            self.calibration_progress.setLabelText(f"正在测 第 {index}/{total} 个频点（{freq} Hz）")

    def _cancel_calibration(self):
        thread = self.calibration_thread
        if thread is not None:
            thread.cancel()
            if self.calibration_progress is not None and self.calibration_progress.isVisible():
                self.calibration_progress.setLabelText("正在取消…")

    def _close_calibration_progress(self):
        if self.calibration_progress is not None:
            self.calibration_progress.close()
            self.calibration_progress.deleteLater()
            self.calibration_progress = None
        self.calibrate_button.setEnabled(not self.lock.isChecked())
        self._status()

    def _calibration_done(self, gains):
        self._close_calibration_progress()
        current = self.profile()
        try:
            profile = replace(current, bands=tuple(gains))
        except ValueError:
            QMessageBox.warning(self, "校准未完成", "校准结果超出均衡器允许范围，当前均衡器参数未更改。")
            return
        self.load(profile)
        self._notify("校准完成（已写入均衡器，点「应用到整机」后生效）")

    def _calibration_failed(self, message):
        self._close_calibration_progress()
        QMessageBox.warning(self, "校准未完成", message + "\n\n当前均衡器参数未更改。")

    def _calibration_cancelled(self):
        self._close_calibration_progress()
        self._notify("已取消校准，均衡器参数未更改。")

    def _calibration_thread_finished(self):
        thread = self.calibration_thread
        self.calibration_thread = None
        if thread is not None:
            thread.deleteLater()

    def _notify(self, text):
        window = self.window()
        status_bar = getattr(window, "statusBar", None)
        if callable(status_bar):
            try:
                status_bar().showMessage(text, 12000)
            except (AttributeError, RuntimeError):
                pass
        self.note.setText(text)

    def closeEvent(self, event):
        thread = self.calibration_thread
        if thread is not None:
            thread.cancel()
            thread.wait(3000)
        super().closeEvent(event)

    def hideEvent(self, event):
        self.stop_sync()
        super().hideEvent(event)

    def restore(self):
        self.stop_sync()
        if self.saved() is None:
            return
        name = self.devices.currentText()
        answer = QMessageBox.question(self, "恢复原设置",
                                      f"移除 {name} 的 EveTech 音效？其他设备及原有 APO 配置将保留。",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes and self._write(None):
            self.note.setText("已移除此设备的 EveTech 音效，当前参数保留为草稿。")

    def _write(self, profile, *, enabled=None):
        try:
            if self.config.path != apo.config_file():
                raise ValueError("APO 配置位置已更改，请刷新。")
            if ((profile is not None and profile.realtime)
                    or (enabled and any(p.realtime for p in self.config.profiles.values()))):
                dsp.ensure_installed()
            if enabled is not None:
                self.config = self.config.set_enabled(enabled)
            else:
                self.config = self.config.update(self.guid, profile)
        except (OSError, ValueError) as error:
            self.stop_sync()
            QMessageBox.warning(self, "未写入配置", f"{error}\n\n请检查文件权限，或关闭其他配置编辑器后刷新。")
            return False
        self._status()
        return True

    def import_profile(self):
        self.stop_sync()
        name, _ = QFileDialog.getOpenFileName(self, "导入音效配置", "", "EveTech 音效 (*.json)")
        if not name:
            return
        try:
            with Path(name).open("rb") as stream:
                data = stream.read(16385)
            if len(data) > 16384:
                raise ValueError("配置文件过大。")
            self.load(Profile.loads(data))
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "无法导入", str(error))

    def export_profile(self):
        name, _ = QFileDialog.getSaveFileName(self, "导出音效配置", "EveTech-EQ.json", "EveTech 音效 (*.json)")
        if name:
            try:
                path = Path(name)
                if path.suffix.lower() != ".json":
                    raise ValueError("配置文件需要使用 .json 扩展名。")
                path.write_text(self.profile().dumps(), encoding="utf-8")
            except (ValueError, OSError) as error:
                QMessageBox.warning(self, "无法导出", str(error))
