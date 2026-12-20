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
from PySide6.QtGui import QImage

from evetech import wallpaper, wallpaper_online as online
from evetech.ui.wallpaper_preview import InstallDialog
from evetech.ui.wallpaper import WallpaperPage


# Two 1x1 frames. Tests must not need access to the Lively CDN.
FRAME = bytes.fromhex("2c0000000001000100000202440100")
LOOP = bytes.fromhex("47494638396101000100800000000000ffffff") + FRAME * 2 + b";"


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

    def test_official_links_keep_cdn_revision_but_never_supply_a_host_or_zip(self):
        self.mock_download(b'href="/wallpapers/alpha-2/" href="/wallpapers/../" href="/wallpapers/alpha-2/" '
                           b'src="https://cdn.livelywallpaper.net/thumbs/alpha-2.ab123.jpg" '
                           b'src="https://other.example/thumbs/alpha-2.bad.jpg"')
        items = online.official_catalog()
        self.assertEqual([s.key for s in items], ["alpha-2"])
        self.assertEqual(items[0].url(False), "https://cdn.livelywallpaper.net/previews/alpha-2.ab123.gif")
        self.assertEqual(items[0].path().name, "alpha-2.ab123.gif")
        self.assertEqual(online._projects(["../a", "a/b", "a.b.c", "a:1", None]), [])

    def test_catalog_has_real_offline_covers(self):
        items = online.bundled_projects()
        self.assertTrue(items)
        for scene in (*online.PROJECTS, *items):
            image = QImage(str(scene.cover))
            self.assertFalse(image.isNull(), scene.asset)
            self.assertGreaterEqual(image.width(), 320)

    def test_apply_loop_reuses_preview_and_reopens_offline(self):
        scene = online.Project("pond", "Pond")
        opener = self.mock_download(LOOP)
        opener.return_value.open.return_value.headers = {"Content-Length": str(len(LOOP))}
        poster = online.obtain(scene, True, Event(), Mock())
        self.assertFalse(scene.downloaded())
        saved = online.obtain(scene, False, Event(), Mock())
        self.assertNotEqual(saved, poster)
        self.assertTrue(scene.downloaded())
        self.assertEqual(online.obtain(scene, True, Event(), Mock()), saved)
        self.assertEqual(opener.call_count, 1)
        with patch.object(wallpaper, "_lively_host", return_value=("exe", self.root)), \
             patch.object(wallpaper, "_launch") as launch:
            online.apply(scene)
            launch.assert_called_once_with("exe", "setwp", "--file", saved)
            saved.write_bytes(LOOP[:19] + FRAME + b";")
            with self.assertRaises(wallpaper.WallpaperError):
                online.apply(scene)
            self.assertEqual(launch.call_count, 1)

    def test_bad_or_cancelled_loop_is_not_published(self):
        scene = online.Project("pond", "Pond")
        for data in (b"<html>blocked</html>", LOOP[:-1], LOOP):
            opener = self.mock_download(data)
            opener.return_value.open.return_value.headers = {}
            cancel = Event()
            if data == LOOP:
                self.assertIsNone(online.obtain(scene, False, cancel, lambda *_: cancel.set()))
            else:
                with self.assertRaises(ValueError):
                    online.obtain(scene, False, cancel, Mock())
            self.assertFalse(scene.path().exists())
            self.assertFalse(scene.path(True).exists())

    def page(self):
        self.app = QApplication.instance() or QApplication([])
        self.enterContext(patch.object(wallpaper, "lively_wallpapers", return_value=[]))
        self.enterContext(patch.object(wallpaper, "dependency_state", side_effect=lambda k: {
            "name": k, "installed": True, "running": True}))
        page = WallpaperPage({}, lambda _: True)
        self.addCleanup(page.close)
        return page

    def test_offline_cards_render_before_catalog_reply_and_apply_without_preview(self):
        page = self.page()
        with patch("evetech.ui.wallpaper.run_job") as jobs, patch.object(page, "open_scene") as select:
            page.show_library("online")
            page.online_tiles[0].apply_button.click()
            select.assert_called_once_with(online.PROJECTS[0], "apply")
            jobs.assert_not_called()
            page.select_source("lively")
            page.turn(12)
            self.assertTrue(all(not t.preview.pixmap().isNull() for t in page.online_tiles))
            jobs.assert_called_once()
            jobs.call_args.args[2]("TimeoutError")
            self.assertEqual(page.offset, 12)
            self.assertTrue(page.online_tiles)
            card = page.online_tiles[0]
            self.assertEqual(card.apply_button.text(), "应用动图")
            card.apply_button.click()
            select.assert_called_with(page.official[12], "apply")

    def test_gallery_reuses_tiles_when_paging_back(self):
        page = self.page()
        page.official = [online.Project(f"tile-{i}", f"Tile {i}") for i in range(12)]
        with patch.object(page, "fetch_cover"):
            page.source = "lively"
            page.offset = 0
            page.refresh_gallery()
            first = page.online_tiles[0]
            page.turn(6)
            page.turn(-6)
            self.assertIs(page.online_tiles[0], first)

    def test_click_apply_while_preview_pending_does_not_restart_network(self):
        page = self.page()
        opener = self.mock_download(LOOP)
        opener.return_value.open.return_value.headers = {}
        item = page.official[0]
        with patch("evetech.ui.wallpaper_preview.run_job") as jobs, \
             patch.object(page, "run_wallpaper") as run, \
             patch.object(online, "apply") as apply:
            page.open_scene(item, "preview")
            page.dialog.apply.click()
            jobs.assert_called_once()
            for i in range(2):
                operation, done, _ = jobs.call_args_list[i].args
                done(operation())
            self.assertEqual(opener.call_count, 1)
            run.assert_called_once()
            run.call_args.args[0]()
            apply.assert_called_once_with(item)
            self.assertIn(item.name, [card["name"] for card in page.wallpaper_data])
            self.assertEqual(page.library, "local")
            self.app.processEvents()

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
