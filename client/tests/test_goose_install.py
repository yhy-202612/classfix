import hashlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from evetech import goose_install


class GooseInstallTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data_dir = Path(directory.name) / "settings"
        self.enterContext(patch.dict(os.environ, {"EVETECH_DATA_DIR": str(self.data_dir)}))
        files = {"GooseDesktop.exe": b"test exe", "GooseModdingAPI.dll": b"test API"}
        self.enterContext(patch.object(goose_install, "_STOCK_FILES", {
            name: hashlib.sha256(data).hexdigest() for name, data in files.items()
        }))
        archive = io.BytesIO()
        with ZipFile(archive, "w") as zip_file:
            for name, data in files.items():
                zip_file.writestr(f"Desktop Goose v0.31/DesktopGoose v0.31/{name}", data)
            zip_file.writestr("Desktop Goose v0.31/DesktopGoose v0.31/Assets/Sound/NotEmbedded/Honk1.mp3", b"test honk")
        self.archive = Path(directory.name) / "goose.zip"
        payload = archive.getvalue()
        self.archive.write_bytes(payload)
        self.enterContext(patch.object(goose_install, "_GOOSE_SIZE", len(payload)))
        self.enterContext(patch.object(goose_install, "_GOOSE_SHA256", hashlib.sha256(payload).hexdigest()))

    def test_install_verified_zip_and_reuse_existing_installation(self):
        folder = goose_install.install_goose(self.archive)
        self.assertEqual(folder, self.data_dir / "desktop-goose" / "v0.31")
        self.assertTrue(goose_install.original_goose_available(folder))
        with patch.object(goose_install, "download_archive") as download:
            self.assertEqual(goose_install.install_goose(), folder)
        download.assert_not_called()

    def test_download_install_reports_verification_and_installation(self):
        events = []
        payload = self.archive.read_bytes()

        def fetch(on_progress):
            on_progress("download", len(payload), len(payload))
            return payload

        with patch.object(goose_install, "download_archive", side_effect=fetch):
            folder = goose_install.install_goose(on_progress=lambda *event: events.append(event))
        self.assertTrue(goose_install.original_goose_available(folder))
        self.assertEqual(events, [("download", len(payload), len(payload)), ("verify", 0, 0), ("install", 0, 0)])

    def test_reject_modified_zip_before_extraction(self):
        data = self.archive.read_bytes()
        self.archive.write_bytes(b"!" + data[1:])
        with self.assertRaisesRegex(goose_install.GooseInstallError, "不是官方的"):
            goose_install.install_goose(self.archive)
        self.assertFalse(self.data_dir.exists())

    def test_failure_preserves_an_existing_installation(self):
        folder = goose_install.install_goose(self.archive)
        (folder / "GooseDesktop.exe").write_bytes(b"user file")
        alternate = goose_install.install_goose(self.archive)
        self.assertNotEqual(alternate, folder)
        self.assertEqual((folder / "GooseDesktop.exe").read_bytes(), b"user file")
        self.assertTrue(goose_install.original_goose_available(alternate))

    def test_download_links_are_limited_to_itch_io(self):
        for url in ("http://samperson.itch.io/desktop-goose/purchase",
                    "https://samperson.itch.io@other.example/desktop-goose/purchase",
                    "https://samperson.itch.io/other/purchase"):
            with self.subTest(url=url), self.assertRaises(goose_install.GooseInstallError):
                goose_install._official_url(url)
        with self.assertRaises(goose_install.GooseInstallError):
            goose_install._official_url("https://example.com/goose.zip", archive=True)

    def test_prepare_copies_x64_keyboard_helper_next_to_the_runtime(self):
        folder = goose_install.install_goose(self.archive)
        tools = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tools, True)
        mod = tools / "EveTechGooseMod.dll"
        mod.write_bytes(b"mod")
        (tools / "EveTechGoose.exe").write_bytes(b"x64 helper")
        runtime = goose_install.prepare_classroom_goose(folder, mod)
        self.addCleanup(runtime.cleanup)
        root = Path(runtime.name)
        self.assertEqual((root / "EveTechGoose.exe").read_bytes(), b"x64 helper")
        self.assertTrue((root / "Assets" / "Mods" / "EveTech" / "EveTechGooseMod.dll").is_file())

    def test_prepare_without_helper_still_succeeds(self):
        folder = goose_install.install_goose(self.archive)
        tools = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tools, True)
        mod = tools / "EveTechGooseMod.dll"
        mod.write_bytes(b"mod")
        runtime = goose_install.prepare_classroom_goose(folder, mod)
        self.addCleanup(runtime.cleanup)
        root = Path(runtime.name)
        self.assertFalse((root / "EveTechGoose.exe").exists())
        self.assertTrue((root / "GooseDesktop.exe").is_file())

    def test_downloader_prepares_a_movable_copy_without_changing_preferences(self):
        with (patch.object(goose_install, "install_root", return_value=self.archive.parent / "app"),
              patch.object(goose_install, "download_archive", return_value=self.archive.read_bytes()) as fetch):
            path = goose_install.install_goose(portable=True)
            self.assertEqual(path, self.archive.parent / "app/tools/DesktopGoose")
            self.assertEqual(goose_install.install_goose(portable=True), path)
            self.assertEqual(goose_install.install_goose(), path)
            fetch.assert_called_once()
            self.assertFalse(self.data_dir.exists())
            settings = {"desktop_goose_enabled": "0", "desktop_goose_folder": "missing"}
            goose_install.use_portable_goose(settings)
            self.assertEqual(settings, {"desktop_goose_enabled": "0", "desktop_goose_folder": str(path)})
            chosen = goose_install.install_goose(self.archive)
            settings["desktop_goose_folder"] = str(chosen)
            goose_install.use_portable_goose(settings)
            self.assertEqual(settings["desktop_goose_folder"], str(chosen))

    def test_portable_rejects_invalid_zip_and_preserves_existing_folder(self):
        with (patch.object(goose_install, "install_root", return_value=self.archive.parent),
              patch.object(goose_install, "download_archive", return_value=b"unexpected")):
            path = goose_install.portable_goose()
            with self.assertRaises(goose_install.GooseInstallError):
                goose_install.install_goose(portable=True)
            self.assertFalse(path.exists())
            path.mkdir(parents=True)
            (path / "note").write_text("keep")
            with self.assertRaises(goose_install.GooseInstallError):
                goose_install.install_goose(self.archive, portable=True)
            self.assertEqual((path / "note").read_text(), "keep")
