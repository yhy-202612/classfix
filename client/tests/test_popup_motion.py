"""Drive the real Qt timeline directly, including a screen left of the primary."""

import unittest
from unittest.mock import patch

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtWidgets import QApplication

from evetech.ui.overlay import VolumePopup
from evetech.ui.popup_stack import PopupStack


class Screen(QObject):
    availableGeometryChanged = Signal(QRect)

    def __init__(self):
        super().__init__()
        self.area = QRect(-900, 24, 900, 1300)

    def availableGeometry(self):
        return QRect(self.area)

    def resize(self, height):
        self.area.setHeight(height)
        self.availableGeometryChanged.emit(self.availableGeometry())


class PopupMotionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.screen = Screen()
        self.enterContext(patch("evetech.ui.popup_stack.screen_for_window", return_value=self.screen))
        self.stack = PopupStack(self.app)
        self.addCleanup(self.stack.deleteLater)

    def card(self):
        popup = VolumePopup(self.app, self.stack)
        self.addCleanup(popup.close)
        popup.notify(1, 12, False)
        self.lane = self.stack.lanes[self.screen]
        self.clock = self.lane.animation
        return popup

    def finish_phase(self):
        self.assertGreater(self.clock.duration(), 0)
        self.clock.setCurrentTime(self.clock.duration())

    def check_frames(self):
        for ms in range(0, self.clock.duration(), 13):
            self.clock.setCurrentTime(ms)
            for i, popup in enumerate(self.lane.visible):
                shown = popup.mask().boundingRect() if not popup.mask().isEmpty() else popup.rect()
                drawn = shown.intersected(popup.rect()).translated(popup.pos())
                expected = self.screen.area.intersected(popup.geometry())
                if expected.isEmpty():
                    self.assertTrue(drawn.isEmpty())
                else:
                    self.assertEqual(drawn, expected)
                for other in self.lane.visible[i + 1:]:
                    self.assertFalse(popup.geometry().intersects(other.geometry()))
        self.finish_phase()

    def test_arrival_brakes_and_departure_accelerates_within_monitor(self):
        popup = self.card()
        edge = self.screen.area.right()
        self.assertEqual(popup.x(), edge)
        self.clock.setCurrentTime(self.clock.duration() // 2)
        middle = popup.x()
        self.assertLessEqual(middle + popup.mask().boundingRect().width(), edge + 1)
        self.finish_phase()
        dock = popup.x()
        self.assertGreater(edge - middle, middle - dock)
        self.assertTrue(popup.mask().isEmpty())
        self.stack.slide_out(popup)
        self.clock.setCurrentTime(self.clock.duration() // 2)
        self.assertLess(popup.x() - dock, edge - popup.x())
        self.assertEqual(popup.x() + popup.mask().boundingRect().width(), edge + 1)
        self.finish_phase()
        self.assertFalse(popup.isVisible())
        self.assertNotIn(popup, self.stack.placements)

    def test_each_arrival_pushes_the_previous_card_up_from_below(self):
        first, second, third, fourth = [self.card() for _ in range(4)]
        dock = first.y()
        self.check_frames()
        for earlier, incoming in ((first, second), (second, third), (third, fourth)):
            self.assertEqual(earlier.y(), dock)
            self.assertGreater(incoming.y(), dock)
            self.clock.setCurrentTime(self.clock.duration() // 2)
            self.assertLess(earlier.y(), dock)
            self.assertGreater(incoming.y(), dock)
            self.assertEqual(incoming.y() - earlier.y(), earlier.height() + self.lane.GAP)
            self.check_frames()
            self.assertEqual(incoming.y(), dock)
        self.stack.slide_out(second)
        self.stack.slide_out(third)
        while self.clock.state() == self.clock.State.Running:
            self.check_frames()
        self.assertEqual(self.lane.visible, [first, fourth])
        self.assertEqual(fourth.y() - first.y(), first.height() + self.lane.GAP)
        self.assertEqual(fourth.y(), dock)

    def test_overflow_moves_above_screen_and_returns_after_close(self):
        first = self.card()
        self.check_frames()
        self.screen.resize(first.height() + 80)
        self.check_frames()
        second = self.card()
        self.check_frames()
        top = self.screen.area.top()
        self.assertLess(first.y(), top)
        self.assertGreater(first.geometry().bottom(), top)
        self.assertEqual(first.mask().boundingRect().top(), top - first.y())
        third = self.card()
        self.check_frames()
        self.assertLess(first.geometry().bottom(), top)
        self.assertFalse(first.mask().isEmpty())
        self.assertTrue(first.mask().intersected(first.rect()).isEmpty())
        self.assertFalse(self.lane.waiting)
        self.assertEqual(third.geometry().bottom(), self.screen.area.bottom() - self.lane.MARGIN)
        third.close()
        self.check_frames()
        second.close()
        self.check_frames()
        self.assertTrue(first.mask().isEmpty())
        self.assertEqual(first.geometry().bottom(), self.screen.area.bottom() - self.lane.MARGIN)

    def test_resize_and_interrupted_entry_preserve_order_and_clear_masks(self):
        first = self.card()
        self.check_frames()
        self.screen.resize(first.height() + 2 * self.lane.MARGIN)
        self.check_frames()
        second, third = self.card(), self.card()
        self.clock.setCurrentTime(self.clock.duration() // 2)
        second.close()
        self.screen.resize(1200)
        while self.clock.state() == self.clock.State.Running:
            self.check_frames()
        self.assertEqual(self.lane.visible, [first, third])
        self.assertFalse(self.lane.waiting)
        for card in (first, third):
            self.assertTrue(card.mask().isEmpty())
        self.assertLess(first.geometry().bottom(), third.y())
