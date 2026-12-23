import unittest
from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QWidget

from evetech.ui.splash import StartupSplash


class StartupSplashTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QWidget()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)
        self.splash = StartupSplash()
        self.splash.clock = Mock()
        self.splash.clock.elapsed.return_value = 0
        self.splash.begin(self.window)
        self.window.show()
        self.done = QSignalSpy(self.splash.finished)

    def test_slow_start_still_gets_two_colour_peaks_and_one_fade(self):
        splash = self.splash
        splash.clock.elapsed.return_value = 3000
        splash._tick()
        self.assertTrue(splash.isVisible())
        splash.ready()
        colours = []
        for ms in [0, 350, 550, 850, 1000, 1700, 2399]:
            splash.clock.elapsed.return_value = 3000 + ms
            splash._tick()
            image = splash.grab().toImage()
            if ms == 1700:
                self.assertAlmostEqual(splash.windowOpacity(), .5, delta=.01)
            colours.append(image.pixelColor(4, 4))
            self.assertEqual(colours[-1], image.pixelColor(image.width() - 5, image.height() - 5))
        self.assertGreater(colours[0].red(), colours[0].blue())
        self.assertGreater(colours[1].blue(), colours[1].red())
        self.assertLess(colours[2].blue(), colours[1].blue())
        self.assertGreater(colours[3].blue(), colours[2].blue())
        self.assertEqual(colours[3], colours[4])
        self.assertEqual(colours[6].name(), "#fa3258")
        for channel in ("red", "green", "blue"):
            start, mid, end = [getattr(c, channel)() for c in colours[4:]]
            self.assertAlmostEqual(mid, (start + end) / 2, delta=1)
        self.assertEqual(self.done.count(), 0)
        splash.clock.elapsed.return_value = 3000 + splash.COLOUR_MS + splash.FADE_MS
        splash._tick()
        self.assertEqual(self.done.count(), 1)
        self.assertFalse(splash.isVisible())
        self.assertTrue(self.window.isVisible())

    def test_click_skips_once_and_leaves_main_window(self):
        self.splash.ready()
        QTest.mouseClick(self.splash, Qt.MouseButton.LeftButton)
        self.assertEqual(self.done.count(), 1)
        self.assertTrue(self.window.isVisible())

    def test_resize_and_escape(self):
        self.splash.ready()
        self.window.resize(550, 400)
        self.assertEqual(self.splash.size(), self.window.size())
        QTest.keyClick(self.window, Qt.Key.Key_Escape)
        self.assertEqual(self.done.count(), 1)

    def test_hide_during_loading_does_not_reopen_window(self):
        self.splash.ready()
        self.window.hide()
        self.assertFalse(self.splash.isVisible())
        self.assertFalse(self.window.isVisible())
        self.assertEqual(self.done.count(), 1)
