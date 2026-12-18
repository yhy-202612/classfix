import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from evetech.pptx import read_deck
from evetech.repairs import RepairError, batch_relink, repair_one, restore_repair
from evetech.storage import Store
from evetech.ui.repair_center import RepairCenterPage
from test_find import build


class RepairHistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.video = self.root / "素材" / "clip.mp4"
        self.video.parent.mkdir()
        self.video.write_bytes(b"video")
        self.store = Store(self.root / "data")

    def deck(self, name="lesson.pptx", target=r"D:\旧素材\clip.mp4"):
        path = self.root / name
        build(path, target=target)
        return path

    def test_repair_records_and_restore_reverts_original(self):
        deck = self.deck()
        original = deck.read_bytes()
        media = read_deck(deck).media[0]
        backup, target, recorded = repair_one(self.store, deck, media, self.video)
        self.assertTrue(recorded)
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(read_deck(deck).media[0].availability, "present")
        entry, = self.store.repairs()
        self.assertEqual(entry["deck"], str(deck))
        self.assertEqual(entry["backup"], str(backup))
        self.assertEqual(entry["source"], str(self.video))
        self.assertEqual(entry["slide"], 1)
        self.assertTrue(entry["backup_sha256"])
        self.assertTrue(entry["deck_sha256"])

        result = restore_repair(self.store, entry)
        self.assertTrue(result["recorded"])
        self.assertEqual(deck.read_bytes(), original)
        self.assertTrue(self.store.repairs()[0]["restored"])
        with self.assertRaises(RepairError):
            restore_repair(self.store, self.store.repairs()[0])

    def test_restore_refuses_when_deck_was_edited_after_repair(self):
        deck = self.deck()
        media = read_deck(deck).media[0]
        repair_one(self.store, deck, media, self.video)
        entry, = self.store.repairs()
        edited = deck.read_bytes() + b"teacher-edit"
        deck.write_bytes(edited)
        with self.assertRaises(RepairError) as caught:
            restore_repair(self.store, entry)
        self.assertIn("又被修改", str(caught.exception))
        self.assertEqual(deck.read_bytes(), edited)

    def test_restore_refuses_a_changed_backup(self):
        deck = self.deck()
        media = read_deck(deck).media[0]
        backup, _target, _recorded = repair_one(self.store, deck, media, self.video)
        entry, = self.store.repairs()
        backup.write_bytes(b"tampered")
        with self.assertRaises(RepairError) as caught:
            restore_repair(self.store, entry)
        self.assertIn("备份文件内容已变化", str(caught.exception))

    def test_batch_relinks_matching_video_and_skips_other_names(self):
        first = self.deck("first.pptx")
        second = self.deck("second.pptx")
        other = self.deck("other.pptx", r"D:\旧素材\另一个.mp4")
        result = batch_relink([first, second, other], self.video, self.store)
        self.assertEqual(len(result["repaired"]), 2)
        self.assertEqual(len(result["skipped"]), 1)
        for deck in (first, second):
            self.assertEqual(read_deck(deck).media[0].availability, "present")
        for item in result["repaired"]:
            self.assertTrue(Path(item["backup"]).is_file())
        self.assertEqual(read_deck(other).media[0].availability, "missing")
        self.assertEqual(len(self.store.repairs()), 2)

    def test_repair_center_lists_and_restores_record(self):
        deck = self.deck()
        original = deck.read_bytes()
        media = read_deck(deck).media[0]
        repair_one(self.store, deck, media, self.video)
        page = RepairCenterPage(self.store)
        self.addCleanup(page.close)
        self.assertEqual(page.list.count(), 1)
        self.assertTrue(page.restore_button.isEnabled())
        with patch("evetech.ui.repair_center.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Yes), \
                patch("evetech.ui.repair_center.QMessageBox.information"):
            page.restore_selected()
        self.assertEqual(deck.read_bytes(), original)
        self.assertTrue(self.store.repairs()[0]["restored"])
