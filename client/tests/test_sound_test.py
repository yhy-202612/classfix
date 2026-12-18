import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QPushButton

from evetech import sound_test as engine
from evetech.sound_test import MUSIC_SECONDS, PeakMeter, TonePlayer, generate_tone, music_path
from evetech.ui.sound_test import SoundTestDialog


class ToneFileTest(unittest.TestCase):
    def test_generated_tone_is_a_valid_wav(self):
        with tempfile.TemporaryDirectory() as temp:
            path = generate_tone(Path(temp) / "tone.wav", seconds=0.25)
            with wave.open(str(path), "rb") as stream:
                self.assertEqual(stream.getnchannels(), 1)
                self.assertEqual(stream.getsampwidth(), 2)
                self.assertEqual(stream.getframerate(), engine.SAMPLE_RATE)
                self.assertGreaterEqual(stream.getnframes(), engine.SAMPLE_RATE // 4)

    def test_peak_meter_returns_none_without_interface(self):
        meter = PeakMeter()
        try:
            if meter._meter is None:
                self.assertIsNone(meter.read())
            else:
                self.assertIsInstance(meter.read(), float)
        finally:
            meter.close()

    def test_player_reports_backend_availability(self):
        player = TonePlayer()
        self.assertTrue(player.available)
        self.assertTrue(player._winsound or player._qt)

    def test_wav_tone_uses_winsound_so_it_always_sounds(self):
        player = TonePlayer()
        if not player._winsound:
            self.skipTest("winsound is Windows-only")
        with tempfile.TemporaryDirectory() as temp:
            tone = generate_tone(Path(temp) / "tone.wav", seconds=0.1)
            with patch("winsound.PlaySound") as play:
                player.play(tone)
            self.assertEqual(play.call_args.args[0], str(tone))
        with patch("winsound.PlaySound") as play:
            player.stop()
        import winsound
        self.assertEqual(play.call_args.args[1], winsound.SND_PURGE)

class BundledMusicTest(unittest.TestCase):
    def test_bundled_test_music_is_a_short_pcm_wav(self):
        path = music_path()
        self.assertIsNotNone(path)
        self.assertEqual(path.name, "sound-test-music.wav")
        with wave.open(str(path), "rb") as stream:
            self.assertEqual(stream.getsampwidth(), 2)
            self.assertEqual(stream.getnchannels(), 2)
            self.assertGreaterEqual(stream.getframerate(), 22050)
            self.assertAlmostEqual(stream.getnframes() / stream.getframerate(), MUSIC_SECONDS, places=1)


class SoundTestDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, peaks, *, available=True, duration=1.0):
        from shiboken6 import delete

        player = Mock()
        player.available = available
        clock = [0.0]
        sequence = list(peaks)

        def reader():
            return sequence.pop(0) if sequence else 0.0

        dialog = SoundTestDialog(player=player, peak_reader=reader,
                                 clock=lambda: clock[0], duration=duration)
        self.addCleanup(delete, dialog)
        dialog.player = player
        dialog.clock = lambda: clock[0]
        return dialog, player, clock

    def test_start_without_path_uses_bundled_music(self):
        dialog, player, _clock = self.dialog([0.5], duration=10.0)
        self.assertTrue(dialog.music_available)
        self.assertEqual(dialog.play_button.text(), "播放测试音乐")
        self.assertTrue(dialog.start())
        player.play.assert_called_once_with(music_path())

    def test_short_or_broken_tone_file_is_regenerated(self):
        from shiboken6 import delete
        dialog = SoundTestDialog(player=Mock(), peak_reader=lambda: 0.0)
        self.addCleanup(delete, dialog)
        with tempfile.TemporaryDirectory() as temp:
            with patch("evetech.ui.sound_test.tone_path", return_value=Path(temp) / "t.wav"):
                generate_tone(Path(temp) / "t.wav", seconds=0.05)
                path = dialog.ensure_tone()
                with wave.open(str(path), "rb") as stream:
                    self.assertGreaterEqual(stream.getnframes(), int(0.5 * engine.TONE_SECONDS * stream.getframerate()))


    def test_level_follows_reported_peak_and_finishes_with_verdict(self):
        dialog, player, clock = self.dialog([0.4, 0.42])
        with tempfile.TemporaryDirectory() as temp:
            tone = generate_tone(Path(temp) / "tone.wav", seconds=0.1)
            self.assertTrue(dialog.start(tone))
        player.play.assert_called_once()
        clock[0] = 0.5
        dialog.poll()
        self.assertEqual(dialog.level.value(), 40)
        self.assertIn("40%", dialog.peak_label.text())
        clock[0] = 1.1
        dialog.poll()
        self.assertFalse(dialog.running)
        player.stop.assert_called_once()
        self.assertEqual(dialog.level.value(), 42)
        self.assertIn("检测到扬声器输出", dialog.status.text())
        self.assertIn("42%", dialog.status.text())

    def test_weak_output_is_reported_separately(self):
        dialog, _player, clock = self.dialog([0.008], duration=0.0)
        with tempfile.TemporaryDirectory() as temp:
            dialog.start(generate_tone(Path(temp) / "tone.wav", seconds=0.1))
        clock[0] = 0.5
        dialog.poll()
        self.assertIn("输出很弱", dialog.status.text())

    def test_no_output_is_reported(self):
        dialog, _player, clock = self.dialog([0.0], duration=0.0)
        with tempfile.TemporaryDirectory() as temp:
            dialog.start(generate_tone(Path(temp) / "tone.wav", seconds=0.1))
        clock[0] = 0.5
        dialog.poll()
        self.assertIn("未检测到明显输出", dialog.status.text())

    def test_stop_ends_the_test_and_reenables_buttons(self):
        dialog, player, _clock = self.dialog([0.5], duration=10.0)
        with tempfile.TemporaryDirectory() as temp:
            dialog.start(generate_tone(Path(temp) / "tone.wav", seconds=0.1))
        self.assertFalse(dialog.play_button.isEnabled())
        dialog.stop()
        self.assertFalse(dialog.running)
        player.stop.assert_called_once()
        self.assertTrue(dialog.play_button.isEnabled())
        self.assertFalse(dialog.stop_button.isEnabled())
        self.assertIn("已停止", dialog.status.text())

    def test_clicking_play_and_stop_buttons_runs_and_stops_the_test(self):
        dialog, player, _clock = self.dialog([0.5], duration=10.0)
        dialog.play_button.click()
        self.assertTrue(dialog.running)
        player.play.assert_called_once()
        dialog.stop_button.click()
        self.assertFalse(dialog.running)
        player.stop.assert_called_once()

    def test_unavailable_player_explains_instead_of_playing(self):
        dialog, player, _clock = self.dialog([], available=False)
        with tempfile.TemporaryDirectory() as temp:
            self.assertFalse(dialog.start(generate_tone(Path(temp) / "tone.wav", seconds=0.1)))
        player.play.assert_not_called()
        self.assertIn("无法播放音频", dialog.status.text())


class AudioPageSoundTestEntryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_audio_page_has_sound_test_button_but_other_pages_do_not(self):
        from evetech.app import create_window
        from shiboken6 import delete

        with tempfile.TemporaryDirectory() as temp, \
             patch("evetech.app.cloud.load_cache", return_value={"payload": {}}), \
             patch("evetech.app.cloud.cache_fresh", return_value=True):
            window = create_window(Path(temp))
        self.addCleanup(delete, window)
        self.addCleanup(window.watcher.shutdown)
        texts = {item.text() for item in window.pages["audio"][0].findChildren(QPushButton)}
        self.assertIn("声音测试…", texts)
        check_texts = {item.text() for item in window.pages["check"][0].findChildren(QPushButton)}
        self.assertNotIn("声音测试…", check_texts)

    def test_button_opens_the_dialog(self):
        from evetech.ui.device import DevicePage
        from shiboken6 import delete

        page = DevicePage("声音诊断", "", lambda *_: None, (), sound_test=True)
        self.addCleanup(delete, page)
        entry = next(item for item in page.findChildren(QPushButton) if item.text() == "声音测试…")
        with patch("evetech.ui.sound_test.SoundTestDialog") as dialog:
            entry.click()
        dialog.assert_called_once_with(page)
        dialog.return_value.exec.assert_called_once()
        dialog.return_value.deleteLater.assert_called_once()
