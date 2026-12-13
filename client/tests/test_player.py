import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QListWidget, QPushButton

from evetech.recents import drop_path, load_paths, remember_path
from evetech.ui.player import PLAY_RATES, PlayerWindow, launch_player, player_command, player_main
from evetech.ui.video import VideoPage
from test_pptx import make_deck


class RecentsTest(unittest.TestCase):
    def test_most_recent_first_and_deduplicated(self):
        value = remember_path(None, "D:/a.mp4")
        for name in ("b", "c", "d", "e", "f", "a"):
            value = remember_path(value, f"D:/{name}.mp4")
        self.assertEqual([Path(p).name for p in load_paths(value)],
                         ["a.mp4", "f.mp4", "e.mp4", "d.mp4", "c.mp4"])
        self.assertEqual(load_paths(remember_path(value, "D:/a.mp4"))[0], "D:/a.mp4")

    def test_invalid_values_are_ignored(self):
        for bad in ("", "not json", "[1, 2]", '{"a": 1}', None):
            with self.subTest(value=bad):
                self.assertEqual(load_paths(bad), [])
        self.assertEqual(load_paths('[null, 5, "C:/x.mp4", ""]'), ["C:/x.mp4"])

    def test_drop_path(self):
        value = remember_path(remember_path(None, "C:/a.mp4"), "C:/b.mp4")
        value = drop_path(value, "C:/a.mp4")
        self.assertEqual(load_paths(value), ["C:/b.mp4"])


class PlayerProcessTest(unittest.TestCase):
    def test_command_keeps_player_mode_and_rate(self):
        command = player_command(Path("C:/videos/clip.mp4"), 1.5)
        self.assertIn("--play-video", command)
        self.assertEqual(command[-4:], ["--play-video", "C:\\videos\\clip.mp4" if os.name == "nt" else "C:/videos/clip.mp4",
                                        "--rate", "1.5"])
        self.assertEqual(command[0], sys.executable)

    def test_frozen_build_runs_the_exe_itself(self):
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", "C:/Apps/EveTech.exe"):
            self.assertEqual(player_command("C:/v.mp4")[:2], ["C:/Apps/EveTech.exe", "--play-video"])

    def test_launch_uses_a_separate_process(self):
        with tempfile.TemporaryDirectory() as temp:
            clip = Path(temp) / "clip.mp4"
            clip.write_bytes(b"video")
            with patch("evetech.ui.player.subprocess.Popen") as popen:
                launch_player(clip, 1.25)
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0][-4:], ["--play-video", str(clip), "--rate", "1.25"])
        self.assertEqual(popen.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")

    def test_launch_refuses_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            launch_player(Path(tempfile.gettempdir()) / "missing-video.mp4")

    def test_player_main_requires_existing_file(self):
        app = QApplication.instance() or QApplication([])
        self.assertIsInstance(app, QApplication)
        with patch("evetech.ui.player.QMessageBox.warning") as warning:
            self.assertEqual(player_main(["C:/definitely/missing.mp4"]), 1)
        warning.assert_called_once()
        self.assertEqual(player_main([]), 2)


class PlayerWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_rate_change_reaches_the_media_player(self):
        from shiboken6 import delete
        from PySide6.QtCore import QUrl
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            clip = Path(temp) / "clip.mp4"
            clip.write_bytes(b"not a real video")
            window = PlayerWindow(clip)
            self.addCleanup(delete, window)
            self.assertIn(1.0, PLAY_RATES)
            self.assertEqual(window.rate.currentData(), 1.0)
            with patch.object(window.player, "setPlaybackRate") as set_rate:
                window.rate.setCurrentIndex(PLAY_RATES.index(2.0))
            set_rate.assert_called_once_with(2.0)
            window.stop()
            window.player.setSource(QUrl())
            window.close()

    def test_written_playback_rate_is_in_the_speed_menu(self):
        self.assertEqual(PLAY_RATES, (0.5, 0.75, 1.0, 1.25, 1.5, 2.0))

    def test_starting_rate_and_volume_match_the_controls(self):
        from shiboken6 import delete
        from PySide6.QtCore import QUrl
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            clip = Path(temp) / "clip.mp4"
            clip.write_bytes(b"not a real video")
            window = PlayerWindow(clip, rate=1.5)
            self.addCleanup(delete, window)
            self.assertEqual(window.rate.currentData(), 1.5)
            self.assertEqual(window.player.playbackRate(), 1.5)
            for value in (0, 25, 50, 100):
                window.volume.setValue(value)
                self.assertAlmostEqual(window.audio.volume(), value / 100.0)
            window.stop()
            window.player.setSource(QUrl())
            window.close()


class PlayerWindowClicksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pause_and_stop_buttons_click_through(self):
        from shiboken6 import delete
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            clip = Path(temp) / "clip.mp4"
            clip.write_bytes(b"not a real video")
            window = PlayerWindow(clip)
            self.addCleanup(delete, window)
            from PySide6.QtMultimedia import QMediaPlayer
            with patch.object(window.player, "playbackState",
                              return_value=QMediaPlayer.PlaybackState.PlayingState), \
                 patch.object(window.player, "pause") as pause:
                window.play_button.click()
                pause.assert_called_once()
            with patch.object(window.player, "playbackState",
                              return_value=QMediaPlayer.PlaybackState.PausedState), \
                 patch.object(window.player, "play") as play:
                window.play_button.click()
                play.assert_called_once()
            with patch.object(window.player, "stop") as stop:
                window.stop_button.click()
                stop.assert_called_once()
            window.close()


class VideoPlayerCardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_page(self, values=None):
        from shiboken6 import delete
        values = values if values is not None else {}

        def save(update):
            values.update(update)
            return True

        page = VideoPage(lambda: "", settings=values, save_values=save)
        self.addCleanup(delete, page)
        page.values = values
        page.save_values = save
        return page, values

    def lists(self, page):
        found = page.findChildren(QListWidget)
        return {widget.accessibleName(): widget for widget in found}

    def test_cards_are_renamed_and_placed_side_by_side(self):
        page, _values = self.make_page()
        texts = [item.text() for item in page.findChildren(type(page.video_status))]
        self.assertIn("课件视频查找", texts)
        self.assertIn("视频播放器", texts)
        self.assertNotIn("课件视频清单", texts)
        names = self.lists(page)
        self.assertIn("最近查找的课件", names)
        self.assertIn("最近播放的视频", names)

    def test_played_videos_are_remembered_newest_first_and_capped(self):
        page, values = self.make_page()
        with tempfile.TemporaryDirectory() as temp:
            paths = []
            for index in range(6):
                clip = Path(temp) / f"clip{index}.mp4"
                clip.write_bytes(b"video")
                paths.append(clip)
                with patch("evetech.ui.video.launch_player") as launch:
                    self.assertTrue(page.play_video(clip))
                launch.assert_called_once()
            remembered = load_paths(values["recent_video_paths"])
        self.assertEqual(len(remembered), 5)
        self.assertEqual(Path(remembered[0]), paths[-1])
        self.assertNotIn(str(paths[0]), remembered)

    def test_recent_rows_are_shown_and_playable(self):
        with tempfile.TemporaryDirectory() as temp:
            clip = Path(temp) / "lesson clip.mp4"
            clip.write_bytes(b"video")
            page, values = self.make_page({"recent_video_paths": remember_path(None, clip)})
            page.render()
            widget = self.lists(page)["最近播放的视频"]
            self.assertEqual(widget.count(), 1)
            self.assertIn("可用", widget.item(0).text())
            with patch("evetech.ui.video.launch_player") as launch:
                page.play_recent_video(widget.item(0))
            launch.assert_called_once()

    def test_open_mode_choices(self):
        page, _values = self.make_page()
        with tempfile.TemporaryDirectory() as temp:
            clip = Path(temp) / "clip.mp4"
            clip.write_bytes(b"video")
            page.video_mode.setCurrentIndex(1)
            with patch.object(page, "open_with") as choose, patch("evetech.ui.video.launch_player") as launch, \
                 patch("evetech.ui.video.os.startfile") as startfile:
                page.play_video(clip)
                self.assertTrue(startfile.called)
                startfile.reset_mock()
                page.video_mode.setCurrentIndex(2)
                page.play_video(clip)
                choose.assert_called_once_with(clip)
                page.video_mode.setCurrentIndex(0)
                page.play_video(clip)
                launch.assert_called_with(clip, 1.0)

    def test_library_buttons_click_through_to_preview_and_player(self):
        from shiboken6 import delete
        from evetech.ui.video_library import VideoLibraryDialog

        received = []
        with tempfile.TemporaryDirectory() as temp:
            deck = Path(temp) / "lesson.pptx"
            make_deck(deck)
            with patch("evetech.ui.video_library.run_job", side_effect=lambda run, done, failed: done(run())):
                dialog = VideoLibraryDialog(deck_path=deck, on_open_player=received.append)
                self.addCleanup(delete, dialog)
                if dialog.player is None:
                    self.skipTest("Qt Multimedia is unavailable")
                with patch.object(dialog.player, "play") as play:
                    dialog.play_button.click()
                play.assert_called_once()
                dialog.player_button.click()
            self.assertEqual(len(received), 1)
            self.assertTrue(received[0].is_file())
            received[0].unlink()

    def test_missing_recent_file_is_reported_without_playing(self):
        page, _values = self.make_page()
        item = Mock()
        item.data.return_value = "C:/gone/missing.mp4"
        with patch("evetech.ui.video.launch_player") as launch:
            page.play_recent_video(item)
        launch.assert_not_called()
        self.assertIn("找不到视频文件", page.video_status.text())

    def test_dialog_can_hand_media_to_the_player(self):
        from shiboken6 import delete
        from evetech.ui.video_library import VideoLibraryDialog

        received = []
        with tempfile.TemporaryDirectory() as temp:
            deck = Path(temp) / "lesson.pptx"
            make_deck(deck)
            with patch("evetech.ui.video_library.run_job", side_effect=lambda run, done, failed: done(run())):
                dialog = VideoLibraryDialog(deck_path=deck, on_open_player=received.append)
                self.addCleanup(delete, dialog)
                self.assertEqual(dialog.play_button.text(), "窗口内预览")
                self.assertTrue(dialog.player_button.isEnabled())
                dialog.open_in_player()
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0].read_bytes(), b"sample")
            self.assertTrue(received[0].is_file())
            received[0].unlink()


if __name__ == "__main__":
    unittest.main()
