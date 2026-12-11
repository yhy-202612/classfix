import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evetech.pptx import Media, read_deck
from evetech.video_preview import PreviewError, prepare_video
from test_pptx import make_deck


class VideoPreviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.deck = self.root / "课件.pptx"
        make_deck(self.deck, embedded=b"embedded video fixture")

    def test_embedded_preview_extracts_bytes_without_touching_deck(self):
        before = hashlib.sha256(self.deck.read_bytes()).digest()
        media = read_deck(self.deck).media[0]
        preview = prepare_video(self.deck, media)
        self.addCleanup(preview.close)
        self.assertEqual(preview.path.read_bytes(), b"embedded video fixture")
        self.assertEqual(preview.path.name, "video.mp4")
        self.assertEqual(hashlib.sha256(self.deck.read_bytes()).digest(), before)
        preview.close()
        self.assertFalse(preview.path.exists())

    def test_local_link_is_not_copied_or_deleted(self):
        path = self.root / "clip with space.mp4"
        path.write_bytes(b"local video fixture")
        media = read_deck(self.deck).media[1]
        preview = prepare_video(self.deck, media)
        self.assertEqual(preview.path, path)
        self.assertIsNone(preview.temporary)
        preview.close()
        self.assertTrue(path.is_file())
        path.unlink()
        with self.assertRaises(PreviewError):
            prepare_video(self.deck, media)

    def test_missing_and_remote_references_are_not_opened(self):
        for url in ("https://example.invalid/a.mp4", "file://server/share/a.mp4"):
            with self.subTest(url=url):
                make_deck(self.deck, target=url)
                with self.assertRaises(PreviewError):
                    prepare_video(self.deck, read_deck(self.deck).media[1])
        media = Media(1, "broken", "", "missing")
        with self.assertRaises(PreviewError):
            prepare_video(self.deck, media)

    def test_large_embedded_media_is_refused_before_extraction(self):
        media = read_deck(self.deck).media[0]
        with patch("evetech.video_preview.MAX_EXTRACT", 1):
            with self.assertRaisesRegex(PreviewError, "512 MiB"):
                prepare_video(self.deck, media)

    def test_local_executable_disguised_as_video_reference_is_not_opened(self):
        (self.root / "program.exe").write_bytes(b"not a video")
        media = Media(1, "linked", "program.exe", "present")
        with self.assertRaises(PreviewError):
            prepare_video(self.deck, media)


class VideoLibraryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_table_lists_real_references_and_play_opens_embedded_preview(self):
        from shiboken6 import delete
        from evetech.ui.video_library import VideoLibraryDialog

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "lesson.pptx"
            make_deck(path)
            with patch("evetech.ui.video_library.run_job", side_effect=lambda run, done, fail: done(run())):
                dialog = VideoLibraryDialog()
                self.addCleanup(delete, dialog)
                dialog.scan(path)
                self.assertEqual(dialog.table.rowCount(), 2)
                self.assertEqual(dialog.table.item(0, 0).text(), "1")
                self.assertEqual(dialog.table.item(0, 2).text(), "内嵌")
                self.assertEqual(dialog.table.item(1, 2).text(), "外部链接")
                if dialog.player is None:
                    self.assertFalse(dialog.play_button.isEnabled())
                    return
                self.assertTrue(dialog.play_button.isEnabled())
                with patch.object(dialog.player, "play") as play:
                    dialog.play_selected()
                play.assert_called_once()
                self.assertEqual(dialog.preview.path.read_bytes(), b"sample")
                self.assertEqual(Path(dialog.player.source().toLocalFile()), dialog.preview.path)
                extracted = dialog.preview.path
                dialog.table.selectRow(1)
                self.assertFalse(dialog.play_button.isEnabled())
                dialog.reject()
                self.assertFalse(extracted.exists())
                self.assertIsNone(dialog.preview)

    def test_keyboard_seek_updates_player_but_position_refresh_does_not(self):
        from shiboken6 import delete
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from evetech.ui.video_library import VideoLibraryDialog

        dialog = VideoLibraryDialog()
        self.addCleanup(delete, dialog)
        if dialog.player is None:
            self.skipTest("Qt Multimedia is unavailable")
        dialog.seek.setEnabled(True)
        with (patch.object(dialog.player, "duration", return_value=15000),
              patch.object(dialog.player, "position", return_value=3000),
              patch.object(dialog.player, "setPosition") as seek):
            QTest.keyClick(dialog.seek, Qt.Key.Key_End)
            seek.assert_called_once_with(15000)
            seek.reset_mock()
            dialog.update_position()
            seek.assert_not_called()
            self.assertEqual(dialog.seek.value(), 200)

    def test_video_page_opens_library_without_choosing_a_symptom(self):
        from shiboken6 import delete
        from PySide6.QtWidgets import QPushButton
        from evetech.ui.video import VideoPage

        page = VideoPage(lambda: "")
        self.addCleanup(delete, page)
        entry = next(item for item in page.findChildren(QPushButton) if item.text() == "检索课件视频")
        with patch("evetech.ui.video.VideoLibraryDialog") as library:
            entry.click()
        library.assert_called_once()
        args, kwargs = library.call_args
        self.assertEqual(args, (page, None))
        self.assertEqual(kwargs["on_deck"].__self__, page)
        library.return_value.exec.assert_called_once()
        library.return_value.deleteLater.assert_called_once()
        self.assertEqual(page.stage, 0)

    def test_closing_during_preparation_discards_the_completed_preview(self):
        from shiboken6 import delete
        from unittest.mock import Mock
        from evetech.ui.video_library import VideoLibraryDialog
        from evetech.pptx import read_deck

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "lesson.pptx"
            make_deck(path)
            dialog = VideoLibraryDialog()
            self.addCleanup(delete, dialog)
            dialog.scan_finished(read_deck(path))
            if dialog.player is None:
                return
            dialog.deck_path = path
            with patch("evetech.ui.video_library.run_job") as job:
                dialog.play_selected()
            completed = job.call_args.args[1]
            dialog.reject()
            preview = Mock()
            with patch.object(dialog.player, "play") as play:
                completed((preview, ""))
            preview.close.assert_called_once()
            play.assert_not_called()
            self.assertIsNone(dialog.preview)
