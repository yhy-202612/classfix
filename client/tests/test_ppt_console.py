from dataclasses import replace
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock, patch

from evetech import ppt_console as console, ppt_menu as menu, ppt_trace as trace

DECK = r"C:\中文目录\A & B (1).pptx"
REPORT = "11111111-2222-3333-4444-555555555555"


def xml(provider="Application Error", number=1000, fields=""):
    return f"""<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
    <System><Provider Name="{provider}"/><EventID>{number}</EventID>
    <TimeCreated SystemTime="2026-12-20T00:45:03.456Z"/><Execution ProcessID="321"/>
    <EventRecordID>654</EventRecordID></System>
    <EventData>{fields}</EventData></Event>"""


def crash():
    return trace.parse_entry(xml(fields=f"""
      <Data Name="AppName">POWERPNT.EXE</Data><Data Name="ModuleName">Mso.dll</Data>
      <Data Name="ExceptionCode">c0000005</Data><Data Name="ProcessId">0x2a</Data>
      <Data Name="IntegratorReportId">{REPORT}</Data>"""))


def collection(*items):
    return Obj(Count=len(items), Item=lambda index: items[index - 1])


class EvidenceTests(unittest.TestCase):
    def test_application_event_has_target_pid_and_original_fields(self):
        row = crash()
        self.assertEqual(row.pid, 42)
        self.assertEqual(row.level, "错误")
        self.assertEqual(row.record, "654")
        self.assertIn("ModuleName=Mso.dll", row.text)
        self.assertIn("ExceptionCode=c0000005", row.text)
        self.assertIsNone(trace.parse_entry(xml(fields="<Data>EXCEL.EXE</Data>")))
        self.assertIsNone(trace.parse_entry(xml("Unrelated", fields="<Data>POWERPNT.EXE</Data>")))
        self.assertIsNone(trace.parse_entry("<incomplete"))
        self.assertIsNone(trace.parse_entry(xml()))

    def test_alert_not_attributed_to_windows_event_writer(self):
        raw = f"<Data>Microsoft PowerPoint</Data><Data>无法打开 {DECK.replace('&','&amp;')}</Data>"
        row = trace.parse_entry(xml("Microsoft Office 16 Alerts", 300, raw))
        self.assertIsNone(row.pid)
        self.assertEqual(row.level, "错误")
        self.assertIn(DECK, row.text)
        scope = trace.Scope(DECK, 0)
        self.assertIn("原文含目标路径", scope.event_scope(row))
        self.assertIsNone(scope.event_scope(replace(row, text=r"PowerPoint C:\other\A & B (1).pptx")))
        self.assertIsNone(trace.parse_entry(xml("Microsoft Office 16 Alerts", 300, "<Data>Excel</Data>")))

    def test_pid_reuse_prior_events_and_wer_join(self):
        row = crash()
        scope = trace.Scope(DECK, row.timestamp-1)
        self.assertIsNone(scope.event_scope(row))
        scope.bind(42, row.timestamp-3)
        with patch.object(trace, "process_start", return_value=row.timestamp-2):
            self.assertIsNone(scope.event_scope(row))
        with patch.object(trace, "process_start", return_value=None):
            self.assertIsNone(scope.event_scope(replace(row, timestamp=row.timestamp-4)))
            self.assertIsNone(scope.event_scope(replace(row, created=row.timestamp-30)))
            self.assertIn("未确认", scope.event_scope(row))
            self.assertIn("报告 ID 匹配", scope.event_scope(replace(row, pid=None, number=1001)))
            self.assertIsNone(scope.event_scope(replace(row, pid=None, number=1001, report="")))

    def test_exact_document_and_show_only(self):
        other = Obj(FullName=r"D:\中文目录\A & B (1).pptx")
        target = Obj(FullName=DECK.lower(), Slides=collection(0, 1), ReadOnly=-1)
        app = Obj(Presentations=collection(other), ProtectedViewWindows=collection(),
                  SlideShowWindows=collection(Obj(Presentation=other)))
        self.assertFalse(list(trace.documents(app, DECK)))
        self.assertIsNone(trace.slideshow(app, DECK))
        app.ProtectedViewWindows = collection(Obj(Presentation=target))
        self.assertIn("受保护", next(trace.documents(app, DECK)))
        app.Presentations = collection(other, target)
        self.assertIn("总数=2", list(trace.documents(app, DECK))[1])
        app.SlideShowWindows = collection(Obj(Presentation=target, View=Obj(Slide=Obj(SlideIndex=2), State=1)))
        self.assertIn("第 2 页", trace.slideshow(app, DECK))

    def test_modal_message_once_per_visible_dialog(self):
        original = "PowerPoint 无法读取 " + DECK
        message = (100, 42, "Microsoft PowerPoint", [original])
        old = (101, 42, "Microsoft PowerPoint", ["无法打开原有文件"])
        stop, ready = Event(), Event()
        scope = trace.Scope(DECK, 0)
        scope.bind(42, 100)
        scope.launched.set()
        batches = iter([[old], [old, message], [message], [], [message]])
        def poll():
            result = next(batches, None)
            if result is None:
                stop.set()
            return result or []
        log = Mock()
        with patch.object(trace, "_native_dialogs", side_effect=poll), \
                patch.object(trace, "process_start", return_value=100):
            trace.dialog_reader(scope, stop, ready, log)
        self.assertTrue(ready.is_set())
        self.assertEqual(log.call_count, 2)
        self.assertEqual(log.call_args.args[0], "错误")
        self.assertIn(original, log.call_args.args[2])

    def test_reused_instance_is_not_an_implicit_document_match(self):
        scope = trace.Scope(DECK, 0)
        scope.prior = 6
        scope.bind(6, 123)
        with patch.object(trace, "process_start", return_value=123):
            self.assertIn("未确认", scope.dialog_scope(6, "无法打开"))
            self.assertIsNone(scope.dialog_scope(7, "无法打开"))
            scope.bind(8, 123, confirmed=True)
            self.assertIsNone(scope.dialog_scope(6, "无法打开"))
            self.assertIsNone(scope.dialog_scope(8, r"无法打开 D:\A & B (1).pptx"))

    def test_raw_hresult_and_scode(self):
        exc = Exception("busy")
        exc.hresult = -2147352567
        exc.excepinfo = (0, "PowerPoint", "原始消息", None, 0, -2147024891)
        result = trace.error_detail(exc)
        for text in ("0x80020009", "0x80070005", "原始消息"):
            self.assertIn(text, result)


class LaunchTests(unittest.TestCase):
    def test_command_single_quoted_argument_and_no_shell(self):
        exe = os.path.abspath("A B/EveTech.exe")
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", exe):
            helper = Path(exe).parent / "tools" / "PowerPointTrace.exe"
            self.assertEqual(menu.command(), f'"{helper}" --ppt-trace "%1"')
            with patch.object(sys, "executable", str(helper)):
                self.assertEqual(menu.command(), f'"{helper}" --ppt-trace "%1"')
        with patch.object(console.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, create=True), \
                patch.object(console.subprocess, "Popen") as run:
            office = Path("Office 16/POWERPNT.EXE").absolute()
            console.launch(DECK, office)
            self.assertEqual(run.call_args.args[0], [str(office), DECK])
            self.assertNotIn("shell", run.call_args.kwargs)
            with self.assertRaises(FileNotFoundError):
                console.launch(DECK, office.with_name("wps.exe"))

    def test_console_records_flushed_safe_text(self):
        with tempfile.TemporaryDirectory() as d, patch.object(console, "data_directory", return_value=Path(d)):
            screen = Mock()
            log = console.Journal(screen)
            log("错误", "Office", "无法打开\x1b[2J\r\n下一行")
            path = Path(log.file.name)
            body = path.read_text(encoding="utf-8-sig")
            log.close()
            self.assertNotIn("\x1b", body)
            self.assertIn("下一行", body)
            self.assertEqual(screen.write.call_args.args[0], "错误")

    def test_start_before_launch_and_stop_leaves_existing_office_alone(self):
        order = []
        def started(scope, stop, ready, log):
            order.append("ready")
            ready.set()
        child = Mock(pid=900)
        child.poll.return_value = 0
        def launch(*args):
            order.append("launch")
            return child
        with tempfile.TemporaryDirectory() as d, patch.object(console, "powerpoint_exe", return_value="OFFICE"), \
                patch.object(console, "launch", side_effect=launch), \
                patch.object(trace, "process_start", return_value=50), \
                patch.object(trace, "existing_instance", return_value=(101, 50)), \
                patch.object(trace, "dialog_reader", started), patch.object(trace, "watch_events", started), \
                patch.object(trace, "watch_com", lambda *args: None):
            path = Path(d) / "模拟课件 & 20%.PPTM"
            path.write_bytes(b"unchanged")
            console.trace(console.deck_path(path), Mock(), key=lambda: "q")
            self.assertEqual(order, ["ready", "ready", "launch"])
            self.assertEqual(path.read_bytes(), b"unchanged")
            child.terminate.assert_not_called()
            child.kill.assert_not_called()
            with self.assertRaises(ValueError):
                console.deck_path(path.with_suffix(".exe"))
            with self.assertRaises(FileNotFoundError):
                console.deck_path(path.with_suffix(".ppsx"))

    def test_menu_rollback(self):
        fake = {}
        def write(reg, ext, value):
            if ext == ".pptm" and value:
                raise PermissionError()
            fake[ext] = value
        with patch.dict(sys.modules, winreg=Mock()), patch.object(menu, "_write", write), \
                patch.object(menu, "_current", lambda reg, ext: fake.get(ext)):
            with self.assertRaises(PermissionError):
                menu.configure(True)
            self.assertFalse(any(fake.values()))
