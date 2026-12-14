import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch
from zipfile import ZipFile

from PySide6.QtWidgets import QApplication

from evetech import wallpaper, wallpaper_online as online
from evetech.ui.wallpaper_preview import InstallDialog


class OnlineTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, EVETECH_DATA_DIR=str(self.root)))
        self.data = b"ftyp" * 70000
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.scene = online.Scene("example", "test", "credit", 1080, 1, len(self.data), self.sha, 100, "abc")

    def mock_download(self, data):
        response = io.BytesIO(data)
        response.status = 200
        return self.enterContext(patch.object(online.urllib.request, "build_opener",
                                             return_value=Mock(open=Mock(return_value=response))))

    def test_download_verify_then_offline_reuse(self):
        request = self.mock_download(self.data)
        progress = Mock()
        path = online.obtain(self.scene, False, Event(), progress)
        self.assertTrue(self.scene.downloaded())
        self.assertEqual(progress.call_args.args, (len(self.data), len(self.data)))
        self.assertEqual(online.obtain(self.scene, True, Event(), progress), path)
        self.assertEqual(request.call_count, 1)
        with patch.object(wallpaper, "_lively_host", return_value=("exe", self.root)), \
             patch.object(wallpaper, "_launch") as launch:
            online.apply(self.scene)
        launch.assert_called_once_with("exe", "setwp", "--file", path)

    def test_cancel_or_bad_media_never_published(self):
        cancel = Event()
        self.mock_download(self.data)
        self.assertIsNone(online.obtain(self.scene, False, cancel, lambda *_: cancel.set()))
        for bad in [b"truncated", b"!" * len(self.data), self.data + b"!"]:
            self.mock_download(bad)
            with self.assertRaises(ValueError):
                online.obtain(self.scene, False, Event(), Mock())
        self.assertEqual(list(self.scene.path().parent.iterdir()), [])

    def test_official_links_are_limited_to_slug_and_store_only(self):
        self.mock_download(b'href="/wallpapers/alpha-2/" href="/wallpapers/../" href="/wallpapers/alpha-2/"')
        items = online.official_catalog()
        self.assertEqual([s.key for s in items], ["alpha-2"])
        with self.assertRaises(ValueError):
            online.obtain(items[0], False, Event(), Mock())

    def test_verified_lively_zip_keeps_settings_on_reapply(self):
        f = io.BytesIO()
        with ZipFile(f, "w") as z:
            z.writestr("LivelyInfo.json", "{}")
            z.writestr("index.html", "abc")
        data = f.getvalue()
        project = online.Project("demo", "Demo", repo="test", size=len(data),
                                 sha256=hashlib.sha256(data).hexdigest())
        with patch.object(online, "PROJECTS", (project,)), \
             patch.object(wallpaper, "_lively_host", return_value=("exe", self.root)), \
             patch.object(wallpaper, "_launch") as launch:
            self.mock_download(data)
            online.obtain(project, False, Event(), Mock())
            online.apply(project)
            folder = launch.call_args.args[-1]
            self.assertEqual((folder / "index.html").read_text(), "abc")
            (folder / "settings").touch()
            online.apply(project)
            self.assertTrue((folder / "settings").exists())

    def test_verified_installer_progress_and_cancellation(self):
        self.enterContext(patch.object(wallpaper, "_windows_user_data"))
        self.enterContext(patch.object(wallpaper, "LIVELY_SETUP_HASH", self.sha))
        self.enterContext(patch.object(wallpaper, "LIVELY_SETUP_SIZE", len(self.data)))
        for cancel, body in [(True, self.data), (False, b"bad"), (False, self.data)]:
            stop = Event()
            events = []
            def progress(stage, n, size):
                events.append((stage, n, size))
                if cancel and n:
                    stop.set()
            with patch.object(wallpaper.urllib.request, "urlopen", return_value=io.BytesIO(body)), \
                 patch.object(wallpaper.subprocess, "run", return_value=Mock(returncode=0)) as run:
                if cancel or body != self.data:
                    with self.assertRaises(wallpaper.WallpaperError):
                        wallpaper.install_lively(progress, stop)
                    run.assert_not_called()
                else:
                    wallpaper.install_lively(progress, stop)
                    self.assertEqual([s[0] for s in events], ["download", "download", "verify", "install"])
                    self.assertEqual(events[1][1:], (len(body), len(body)))
                    run.assert_called_once()

    def test_installer_dialog_shows_real_bytes_and_install_transition(self):
        app = QApplication.instance() or QApplication([])
        d = InstallDialog(None)
        d.update_progress("download", 1024**2, 4*1024**2)
        self.assertIn("25%", d.amount.text())
        self.assertIn("1.0 / 4.0 MB", d.amount.text())
        d.update_progress("install", 4, 4)
        self.assertTrue(d.cancel.isHidden())
        self.assertIn("安装器", d.amount.text())
        d.accept()
        app.processEvents()

    def test_bundled_catalog(self):
        scenes = online.catalog()
        self.assertEqual(len(scenes), 12)
        self.assertTrue(all(s.cover.is_file() and s.url(False).startswith(online.CDN) for s in scenes))
        self.assertEqual(sum(s.height == 1080 for s in scenes), 7)
