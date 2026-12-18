import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from evetech import monitor, preflight
from evetech.presentation_names import PRESENTATION_HOST_PROCESSES, PRESENTATION_PROGIDS


class WpsNamesTest(unittest.TestCase):
    def test_powerpoint_and_wps_entries_are_available(self):
        self.assertEqual(PRESENTATION_PROGIDS[0], "PowerPoint.Application")
        for progid in ("KWPP.Application", "Kwpp.Application", "WPS.Application"):
            self.assertIn(progid, PRESENTATION_PROGIDS)
        for name in ("powerpnt.exe", "wpp.exe", "kwpp.exe", "wps.exe", "wpsoffice.exe"):
            self.assertIn(name, PRESENTATION_HOST_PROCESSES)


@unittest.skipUnless(sys.platform == "win32", "Windows COM")
class WpsCompatibilityTest(unittest.TestCase):
    def test_monitor_falls_back_to_native_wps_progid(self):
        app = SimpleNamespace(Path=r"C:\Program Files\Kingsoft\WPS Office\office6\wpp.exe")
        calls = []

        def active(progid, dynamic=True):
            calls.append(progid)
            if progid == "KWPP.Application":
                return app
            raise OSError("not running")

        with patch("comtypes.client.GetActiveObject", side_effect=active):
            found, progid = monitor._active_presentation_application()
        self.assertIs(found, app)
        self.assertEqual(progid, "KWPP.Application")
        self.assertEqual(calls[:2], ["PowerPoint.Application", "KWPP.Application"])

    def test_wps_vendor_is_detected_even_through_powerpoint_progid(self):
        app = SimpleNamespace(Path=r"C:\Users\teacher\AppData\Local\Kingsoft\WPS Office\office6\wps.exe")
        with patch.object(preflight, "com_server_path", return_value=None):
            self.assertEqual(monitor._presentation_vendor(app, "PowerPoint.Application"), "wps")
            self.assertEqual(monitor._presentation_vendor(app, "KWPP.Application"), "wps")

    def test_probe_tries_wps_native_progid_after_powerpoint_fails(self):
        app = SimpleNamespace(Version="12.1", Path=r"C:\Kingsoft\WPS Office\office6\wpp.exe", Quit=Mock())
        created = []

        def create(progid):
            created.append(progid)
            if progid == "KWPP.Application":
                return app
            raise OSError("not registered")

        with patch("comtypes.CoInitialize"), patch("comtypes.CoUninitialize"), \
                patch("comtypes.client.GetActiveObject", side_effect=OSError("not running")), \
                patch("comtypes.client.CreateObject", side_effect=create), \
                patch.object(preflight, "_run_slide_show_probe", return_value=(True, "")), \
                patch.object(preflight, "com_server_path", return_value=None):
            ok, text = preflight.probe_presentation_api()
        self.assertTrue(ok)
        self.assertIn("WPS", text)
        self.assertIn("人工确认", text)
        self.assertIn("KWPP.Application", created)
        app.Quit.assert_called_once()
