import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from evetech.windows_events import recent_powerpoint_log
from evetech.monitor import session_powerpoint_pids


class TrackingSources(unittest.TestCase):
    def test_read_prior_office_alert_and_crash(self):
        def row(number, source, fields):
            return SimpleNamespace(TimeGenerated=datetime.now(), RecordNumber=121,
                                   SourceName=source, EventID=number, StringInserts=fields)
        log = Mock(EVENTLOG_BACKWARDS_READ=1, EVENTLOG_SEQUENTIAL_READ=2)
        log.ReadEventLog.side_effect = [[
            row(300, "Microsoft Office 16 Alerts", ["Microsoft PowerPoint", "修复失败"]),
            row(300, "Microsoft Office 16 Alerts", ["Microsoft Excel", "其他文件"]),
            row(1000, "Application Error", ["POWERPNT.EXE", "example.dll", "0xc0000005"]),
        ], []]
        with patch.dict("sys.modules", win32evtlog=log):
            text = recent_powerpoint_log()
        self.assertIn("修复失败", text)
        self.assertIn("0xc0000005", text)
        self.assertNotIn("其他文件", text)
        log.CloseEventLog.assert_called_once()

    def test_running_process_does_not_require_com(self):
        import os
        def session(pid, dest):
            dest._obj.value = 1 if pid == os.getpid() or pid == 77 else 2
            return 1
        api = Mock()
        api.kernel32.ProcessIdToSessionId.side_effect = session
        processes = [SimpleNamespace(pid=n, info={"name": "POWERPNT.EXE"}) for n in (77, 78)]
        with patch("evetech.monitor.sys.platform", "win32"), patch(
                "evetech.monitor.ctypes.windll", api, create=True), patch(
                "evetech.monitor.psutil.process_iter", return_value=processes):
            self.assertEqual(session_powerpoint_pids(), (77,))
