import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from evetech import apo
from evetech.audio import AudioState, Endpoint
from evetech.calibrate import CalibrationError
from evetech.equalizer import FREQUENCIES, PRESETS, Profile
from evetech.ui.device import DevicePage
from evetech.ui.workspace import Workspace


A = "{11111111-2222-3333-4444-555555555555}"
B = "{22222222-2222-3333-4444-555555555555}"
SPEECH = Profile(PRESETS["清晰人声"])


class ConfigTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(root) / "config.txt"
        self.original = b"\xef\xbb\xbfPreamp: -1 dB\r\n# original \xc3\xa9\nInclude: local.txt"
        self.path.write_bytes(self.original)

    def test_outputs_are_active_render_ids_default_first(self):
        speakers = Endpoint("{0.0.0.00000000}." + A, "Speakers", "可用")
        hdmi = Endpoint(B, "HDMI", "可用")
        state = AudioState([speakers, Endpoint(A, "", "未插入"), Endpoint("invalid", "", "可用"), hdmi], hdmi)
        with patch.object(apo, "read_audio", return_value=state):
            self.assertEqual(apo.outputs(), [apo.Output(B, "HDMI", True), apo.Output(A, "Speakers")])

    def test_profile_limits_and_import(self):
        self.assertEqual(Profile.loads(SPEECH.dumps()), SPEECH)
        with self.assertRaises(ValueError):
            SPEECH.filters(A + "\nDevice: all")
        for data in ({"bands": [0]}, {"bands": [0.01]*12}, {"gain": float("nan")},
                     {"protect": 1}, {"width": True}, {"balance": -101}, {"bass": "4"},
                     {"extra": "Include: other.txt"}, {"gain": 1}, {"gain": -999}, {"format": "unknown"}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                Profile.loads(json.dumps({**json.loads(SPEECH.dumps()), **data}))

    def test_exact_filters_and_headroom(self):
        p = Profile(PRESETS["音乐"], True, 4, 20)
        self.assertEqual(p.preamp, -9)
        self.assertEqual(Profile(gain=5, protect=False).preamp, 5)
        text = p.filters(A)
        self.assertTrue(text.startswith(f"Device: {A}\r\n"))
        self.assertEqual(len(FREQUENCIES), 12)
        self.assertEqual(text.count("; "), 11)
        self.assertIn("LSC Fc 120 Hz Gain 4.0 dB", text)
        self.assertIn("If: outputChannelCount == 2", text)
        self.assertIn("L=0.800000*L R=1.000000*R", text)
        self.assertTrue(text.endswith("EndIf:\r\nDevice: all\r\n"))
        self.assertNotIn("Copy:", Profile().filters(A))
        self.assertIn("L=0.000000*L R=1.000000*R", Profile(balance=100).filters(A))

    def test_response_before_balance_matches_apo_benchmark(self):
        self.assertEqual(Profile().response_plot()["values"], [0]*241)
        self.assertAlmostEqual(SPEECH.response_db(40), -8.67, delta=.05)
        self.assertEqual(SPEECH.response_db(3000), 0)
        bass = Profile(bass_on=True, bass=6)
        self.assertAlmostEqual(bass.response_db(40), -.08, delta=.04)
        self.assertAlmostEqual(bass.response_db(120), -3, places=4)
        self.assertAlmostEqual(bass.response_db(3000), -6, places=3)
        self.assertEqual(Profile(balance=65).response_plot(), Profile().response_plot())
        self.assertNotIn("width", bass.dumps())
        with self.assertRaises(ValueError):
            bass.response_db(0)

    def test_reversible_per_endpoint_even_after_restart(self):
        state = apo.Config.open(self.path).update(A, SPEECH).update(B, Profile())
        self.assertEqual(self.path.with_suffix(".evetech.bak").read_bytes(), self.original)
        state = state.update(A, Profile(bass_on=True))
        self.assertEqual(state.profiles, apo.Config.open(self.path).profiles)
        self.assertEqual(state.raw.count(b"EveTech EQ BEGIN"), 2)
        state = state.update(A, None)
        self.assertEqual(apo.Config.open(self.path).profiles, {B: Profile()})
        self.path.write_bytes(self.path.read_bytes() + b"\n# added elsewhere")
        apo.Config.open(self.path).update(B, None)
        self.assertEqual(self.path.read_bytes(), self.original + b"\n# added elsewhere")

    def test_bypass_retains_all_devices_and_native_text_after_restart(self):
        speaker = Profile(speaker=True)
        self.assertEqual(Profile.loads(speaker.dumps()), speaker)
        enabled = apo.Config.open(self.path).update(A, speaker).update(B, SPEECH)
        paused = enabled.set_enabled(False)
        self.assertTrue(apo.Config.open(self.path).paused)
        self.assertEqual(paused.profiles, {A: speaker, B: SPEECH})
        block = paused.raw[3:-len(self.original[3:])]
        self.assertTrue(all(line.startswith(b"#") for line in block.splitlines()))
        self.assertEqual(apo.Config.open(self.path).set_enabled(True).raw, enabled.raw)
        paused = apo.Config.open(self.path).set_enabled(False).update(A, None)
        self.assertTrue(paused.paused)
        self.assertEqual(paused.profiles, {B: SPEECH})
        self.assertEqual(paused.update(B, None).raw, self.original)
        self.assertFalse(apo.Config.open(self.path).paused)

    def test_speaker_filters_and_combined_headroom(self):
        p = Profile(speaker=True)
        self.assertIn("HPQ Fc 88 Hz Q 0.7071", p.filters(A))
        self.assertLess(p.response_db(31), -16)
        self.assertGreater(p.response_db(175) - p.response_db(430), 3)
        self.assertGreater(p.response_db(2050), p.response_db(4100))
        for warmth, presence in [(-3, -3), (3, 1.5), (5, 4)]:
            for boost in (0, 4, 15):
                profile = Profile(PRESETS["清晰人声"], bool(boost), boost, speaker=True,
                                  warmth=warmth, presence=presence)
                self.assertLess(max(profile.response_db(20 * 1000 ** (i / 1000))
                                    for i in range(1001)), 0)
        for invalid in (dict(speaker=1), dict(warmth=15), dict(presence=float("inf"))):
            with self.assertRaises(ValueError):
                Profile(**invalid)
        # A 1.9.32 entry must remain byte-compatible with the canonical parser.
        self.assertIn('"format":"EveTech.EQ/1"', SPEECH.dumps())
        self.assertNotIn('speaker', SPEECH.dumps())

    def test_external_edits_are_not_overwritten(self):
        state = apo.Config.open(self.path).update(A, SPEECH)
        altered = state.raw.replace(b"31 -5.0", b"31 -9.0")
        self.path.write_bytes(altered)
        with self.assertRaises(ValueError):
            state.update(A, Profile())
        with self.assertRaises(ValueError):
            apo.Config.open(self.path)
        self.assertEqual(self.path.read_bytes(), altered)

    def test_failed_replace_never_truncates_config(self):
        with patch("evetech.apo.os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            apo.Config.open(self.path).update(A, SPEECH)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(list(self.path.parent.glob("evetech-*")))


class TunerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "config.txt"
        self.path.write_bytes(b"# original")
        self.install = self.enterContext(patch("evetech.ui.tuner.dsp.ensure_installed"))
        self.enterContext(patch.object(apo, "config_file", return_value=self.path))
        self.enterContext(patch.object(apo, "device_status", return_value="registered"))
        self.enterContext(patch("evetech.ui.tuner.run_job", side_effect=lambda fn, ok, fail:
                                ok([apo.Output(A, "Speaker"), apo.Output(B, "Display")])))
        self.page = DevicePage("声音诊断", "", lambda _: None, (), sound_test=True)
        self.page.resize(840, 1000)
        self.page.show()
        self.addCleanup(self.page.close)
        self.page.tuner_button.click()
        self.app.processEvents()
        self.t = self.page.tuner

    def test_classic_response_header_at_small_width(self):
        from PySide6.QtWidgets import QLabel
        from evetech.ui.theme import apply_theme
        self.addCleanup(self.app.setStyleSheet, self.app.styleSheet())
        self.addCleanup(self.app.setPalette, self.app.palette())
        self.addCleanup(self.app.setProperty, "evetechGlass", self.app.property("evetechGlass"))
        apply_theme(self.app, glass=False, scheme="sand")
        self.page.resize(600, 1350)
        self.app.processEvents()
        labels = [w for w in self.t.findChildren(QLabel)
                  if w.text() == "频响预估" or "平衡前" in w.text()]
        self.assertEqual(len(labels), 2)
        self.assertLessEqual(abs(labels[0].geometry().center().y() - labels[1].geometry().center().y()), 1)
        for label in labels:
            self.assertFalse(label.wordWrap())
            self.assertGreaterEqual(label.width(), label.fontMetrics().horizontalAdvance(label.text()))

    def test_adjust_and_lock_without_writing(self):
        t = self.t
        self.assertEqual(t.profile(), Profile(realtime=True))
        f = t.eq.bands[0]
        QTest.mouseClick(f, Qt.MouseButton.LeftButton, pos=QPoint(10, 36))
        self.assertEqual(t.profile().bands[0], 12)
        self.assertEqual(t.preset_box.currentText(), "自定义")
        t.lock.click()
        self.assertFalse(f.isEnabled())
        self.assertFalse(t.calibrate_button.isEnabled())
        t.lock.click()
        self.assertTrue(t.calibrate_button.isEnabled())
        t.bass_on.click()
        t.protect.click()
        t.gain.setValue(32)
        t.protect.click()
        self.assertEqual(t.gain.value(), 0)
        self.page.render()
        self.assertIs(self.page.tuner, t)
        self.assertEqual(self.path.read_bytes(), b"# original")

    def test_confirm_sync_cancel_and_undo(self):
        t = self.t
        with patch.object(QMessageBox, "exec", return_value=0):
            t.apply()
        self.assertEqual(self.path.read_bytes(), b"# original")

        def confirm(box):
            box.checkBox().setChecked(True)
            next(b for b in box.buttons() if b.text() == "确认应用").click()

        with patch.object(QMessageBox, "exec", confirm):
            t.apply()
        self.assertEqual(apo.Config.open(self.path).profiles, {A: Profile(realtime=True)})
        t.balance.setValue(20)
        t.balance.setValue(45)
        self.assertTrue(t.sync.isActive())
        t._sync()
        self.assertEqual(apo.Config.open(self.path).profiles[A].balance, 45)
        t.devices.setCurrentIndex(1)
        self.assertFalse(t.sync.isActive())
        t.balance.setValue(99)
        t.devices.setCurrentIndex(0)
        self.assertEqual(t.profile().balance, 45)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            t.restore()
        self.assertEqual(self.path.read_bytes(), b"# original")

    def test_master_and_speaker_classic_and_glass(self):
        t = self.t
        t.load(Profile(speaker=True))
        self.assertEqual(t.profile(), Profile(speaker=True))
        self.assertFalse(t.master.isChecked())
        self.assertEqual(self.path.read_bytes(), b"# original")
        with patch.object(QMessageBox, "exec", lambda box: next(
                b for b in box.buttons() if b.text() == "确认应用").click()):
            t.master.click()
        self.assertTrue(t.master.isChecked())
        saved = self.path.read_bytes()
        t.warmth.setValue(10)
        t.stop.show()
        t.sync.start()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            t.master.click()
        self.assertTrue(t.master.isChecked())
        self.assertEqual(self.path.read_bytes(), saved)
        class Host:
            pages = {"audio": (self.page, None)}
            current_key = "audio"
        bridge = Workspace.__new__(Workspace)
        bridge.active, bridge.window = self.page, Host
        bridge.targets, bridge.changed = {"power": t.master}, lambda: None
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(bridge.perform("audio", "power", "switch", "0"))
            self.assertFalse(t.sync.isActive())
            self.assertFalse(t.apply_button.isEnabled())
            t.refresh()
            self.assertTrue(t.config.paused)
            self.assertEqual(t.profile().warmth, 5)
            self.assertTrue(bridge.perform("audio", "power", "switch", "1"))
        self.assertTrue(t.master.isChecked())
        self.assertEqual(self.path.read_bytes(), saved)

    def test_master_failure_keeps_previous_state(self):
        t = self.t
        t._write(SPEECH)
        self.path.write_bytes(b"# external")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(QMessageBox, "warning") as warning:
            t.master.click()
        self.assertTrue(warning.called)
        self.assertTrue(t.master.isChecked())
        self.assertEqual(self.path.read_bytes(), b"# external")

    def _run_calibration(self, **patches):
        from PySide6.QtWidgets import QMessageBox as Box

        def start(box):
            next(b for b in box.buttons() if b.text() == "开始校准").click()

        with patch.object(Box, "exec", start):
            self.t.calibrate_button.click()
            for _ in range(250):
                self.app.processEvents()
                QTest.qWait(20)
                if self.t.calibration_thread is None:
                    break

    def test_calibration_flow_writes_bands_but_does_not_apply(self):
        t = self.t
        before = t.profile()
        with patch("evetech.ui.tuner.record_calibration", return_value=b"raw") as record, \
                patch("evetech.ui.tuner.analyze_calibration", return_value=(1.5,) * 12) as analyze, \
                patch.object(QMessageBox, "warning") as warning:
            self._run_calibration()
        self.assertTrue(record.called and analyze.called)
        self.assertEqual(t.profile().bands, (1.5,) * 12)
        self.assertEqual(t.profile().bass_on, before.bass_on)
        self.assertEqual(t.profile().balance, before.balance)
        self.assertEqual(t.profile().gain, before.gain)
        self.assertEqual(t.note.text(), "校准完成（已写入均衡器，点「应用到整机」后生效）")
        self.assertFalse(warning.called)
        self.assertEqual(self.path.read_bytes(), b"# original")

    def test_calibration_failure_keeps_the_current_profile(self):
        t = self.t
        before = t.profile()
        with patch("evetech.ui.tuner.record_calibration", side_effect=CalibrationError("测试失败")), \
                patch.object(QMessageBox, "warning") as warning:
            self._run_calibration()
        self.assertEqual(t.profile(), before)
        self.assertTrue(warning.called)
        self.assertIn("测试失败", warning.call_args.args[2])
        self.assertIn("当前均衡器参数未更改", warning.call_args.args[2])

    def test_projected_commands_are_bounded_and_lockable(self):
        class Host:
            pages = {"audio": (self.page, None)}
            current_key = "audio"

        bridge = Workspace.__new__(Workspace)
        bridge.active = self.page
        bridge.window = Host
        bridge.changed = lambda: None
        bridge.targets = {"id": self.t.eq.bands[1]}
        for value in ("25", "-25", "0.5", "nan", "0\n", "1e4"):
            self.assertFalse(bridge.perform("audio", "id", "adjust", value))
        self.assertTrue(bridge.perform("audio", "id", "adjust", "-11"))
        self.assertEqual(self.t.profile().bands[1], -5.5)
        self.t.lock.click()
        self.assertFalse(bridge.perform("audio", "id", "adjust", "0"))
        self.assertEqual(self.path.read_bytes(), b"# original")

    def test_enhancement_controls_and_install_failure(self):
        t = self.t
        t.eq.bands[5].setValue(-3)
        t.enhancers["depth"][0].setValue(85)
        t.recommend.click()
        self.assertEqual(t.profile().bands[5], -1.5)
        self.assertEqual(t.profile().depth, 55)
        t.realtime.click()
        self.assertFalse(t.enhancers["depth"][0].isEnabled())
        self.assertTrue(t._write(t.profile()))
        self.install.assert_not_called()
        previous = self.path.read_bytes()
        t.stop.show()
        t.realtime.click()
        self.assertTrue(t.stop.isHidden())
        self.install.side_effect = OSError("cancelled")
        with patch.object(QMessageBox, "warning") as warning:
            self.assertFalse(t._write(t.profile()))
            warning.assert_called_once()
        self.assertEqual(self.path.read_bytes(), previous)

    def test_glass_realtime_controls_and_master(self):
        t = self.t
        class Host:
            pages = {"audio": (self.page, None)}
            current_key = "audio"
        bridge = Workspace.__new__(Workspace)
        bridge.active, bridge.window = self.page, Host
        bridge.targets = {"depth": t.enhancers["depth"][0], "on": t.realtime}
        bridge.changed = lambda: None
        self.assertTrue(bridge.perform("audio", "depth", "adjust", "73"))
        self.assertEqual(t.profile().depth, 73)
        self.assertTrue(bridge.perform("audio", "on", "switch", "0"))
        self.assertFalse(bridge.perform("audio", "depth", "adjust", "80"))
        self.assertTrue(bridge.perform("audio", "on", "switch", "1"))
        self.assertTrue(t._write(t.profile()))
        self.install.assert_called_once()
        self.install.reset_mock()
        self.assertTrue(t._write(None, enabled=False))
        self.install.assert_not_called()
        self.assertTrue(t._write(None, enabled=True))
        self.install.assert_called_once()
