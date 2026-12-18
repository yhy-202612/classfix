import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from evetech.pptx import read_deck
from evetech.transport_package import PackageError, create_transport_package
from test_find import R, REL, build


class TransportPackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.video = self.root / "素材" / "clip.mp4"
        self.video.parent.mkdir()
        self.video.write_bytes(b"video-data")

    def test_packages_video_and_rewrites_only_the_copy(self):
        deck = self.root / "lesson.pptx"
        build(deck, target=str(self.video))
        original = deck.read_bytes()
        result = create_transport_package(deck, self.root / "out")

        self.assertTrue(result.deck.is_file())
        self.assertEqual(deck.read_bytes(), original)
        self.assertEqual(result.unresolved, [])
        self.assertEqual(len(result.packaged_media), 1)
        packaged = read_deck(result.deck)
        self.assertEqual(len(packaged.media), 1)
        self.assertEqual(packaged.media[0].location, "linked")
        self.assertEqual(packaged.media[0].availability, "present")
        self.assertEqual((result.directory / "media" / "clip.mp4").read_bytes(), b"video-data")
        with ZipFile(result.deck) as archive:
            rels = archive.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8")
        self.assertIn('Target="media', rels)
        self.assertNotIn(str(self.video), rels)
        manifest = json.loads((result.directory / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["deck"], "lesson.pptx")
        self.assertEqual(len(manifest["media"]), 1)
        self.assertTrue((result.directory / "使用说明.txt").is_file())

    def test_resolves_same_name_collisions_without_overwriting(self):
        second = self.root / "另一个" / "clip.mp4"
        second.parent.mkdir()
        second.write_bytes(b"second-video")
        deck = self.root / "two.pptx"
        rels = (
            f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId3" Type="{R}/video" Target="{self.video}" TargetMode="External"/>'
            f'<Relationship Id="rId4" Type="{R}/video" Target="{second}" TargetMode="External"/>'
            '</Relationships>'
        )
        build(deck, parts={"ppt/slides/_rels/slide1.xml.rels": rels})
        result = create_transport_package(deck, self.root / "out")

        self.assertEqual(len(result.packaged_media), 2)
        names = sorted(item["packaged_as"] for item in result.packaged_media)
        self.assertEqual(names, ["media/clip (2).mp4", "media/clip.mp4"])
        self.assertEqual((result.directory / "media" / "clip.mp4").read_bytes(), b"video-data")
        self.assertEqual((result.directory / "media" / "clip (2).mp4").read_bytes(), b"second-video")
        packaged = read_deck(result.deck)
        self.assertEqual(len(packaged.media), 2)
        self.assertTrue(all(media.availability == "present" for media in packaged.media))

    def test_missing_video_is_reported_not_silently_omitted(self):
        deck = self.root / "missing.pptx"
        build(deck, target=str(self.root / "missing.mp4"))
        result = create_transport_package(deck, self.root / "out")
        self.assertEqual(len(result.unresolved), 1)
        self.assertEqual(result.unresolved[0]["name"], "missing.mp4")
        self.assertEqual(result.packaged_media, [])
        self.assertTrue(result.deck.is_file())
        self.assertFalse(read_deck(result.deck).media[0].availability == "present")

    def test_second_package_gets_a_new_folder(self):
        deck = self.root / "same.pptx"
        build(deck, target=str(self.video))
        first = create_transport_package(deck, self.root / "out")
        second = create_transport_package(deck, self.root / "out")
        self.assertNotEqual(first.directory, second.directory)
        self.assertTrue(first.directory.is_dir())
        self.assertTrue(second.directory.is_dir())

    def test_rejects_locked_or_unreadable_file(self):
        deck = self.root / "locked.pptx"
        build(deck, target=str(self.video))
        lock = self.root / "~$locked.pptx"
        lock.write_text("lock", encoding="utf-8")
        with self.assertRaises(PackageError):
            create_transport_package(deck, self.root / "out")
        lock.unlink()
        bad = self.root / "bad.pptx"
        bad.write_bytes(b"not a deck")
        with self.assertRaises(PackageError):
            create_transport_package(bad, self.root / "out")
