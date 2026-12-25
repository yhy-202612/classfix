"""PowerPoint observations for one Explorer launch. No edits, macros or repairs."""
from dataclasses import dataclass
from datetime import datetime
import ntpath
import ctypes
import os
import re
import threading
import time
import xml.etree.ElementTree as ET

import psutil

from . import windows_events as events
from .powerpoint_errors import _DECK_PATH, _classify, _native_dialogs, OfficeLabels
from .presentation_names import OFFICE_EXECUTABLE, POWERPOINT_PROGID

QUERY = events.EVENT_QUERY[:-2] + " or EventID=300]]"


def same_document(left, right):
    def canonical(path):
        return ntpath.normcase(ntpath.normpath(str(path)))
    return ntpath.isabs(str(left)) and canonical(left) == canonical(right)


def path_evidence(text, target):
    paths = _DECK_PATH.findall(text)
    if any(same_document(name, target) for name in paths):
        return "原文含目标路径"
    return None if paths else "未确认所属课件"


def error_detail(exc):
    parts = [type(exc).__name__]
    hr = getattr(exc, "hresult", None)
    if hr is not None:
        parts.append(f"HRESULT=0x{hr & 0xffffffff:08X}")
    elif getattr(exc, "winerror", None) is not None:
        parts.append(f"Win32={exc.winerror}")
    info = getattr(exc, "excepinfo", None)
    if info and len(info) >= 6:
        if info[5]:
            parts.append(f"SCODE=0x{info[5] & 0xffffffff:08X}")
        if info[2]:
            parts.append(str(info[2]))
    if len(parts) < 3:
        parts.append(str(getattr(exc, "strerror", None) or exc))
    return "  ".join(parts)


@dataclass(frozen=True)
class ApplicationEntry:
    timestamp: float
    source: str
    number: int
    record: str
    pid: int | None
    report: str
    text: str
    level: str
    created: float | None = None


def parse_entry(xml):
    """Keep named and positional event data. Execution/@ProcessID is the logger."""
    ns = events.NS
    try:
        if not isinstance(xml, str) or len(xml) > 131072:
            return None
        root = ET.fromstring(xml)
        system = root.find("e:System", ns)
        number = int(system.findtext("e:EventID", namespaces=ns))
        source = system.find("e:Provider", ns).get("Name", "")
        at = datetime.fromisoformat(system.find("e:TimeCreated", ns).get("SystemTime")).timestamp()
        record = system.findtext("e:EventRecordID", "?", ns)
        fields = [(item.get("Name", ""), item.text or "")
                  for item in root.findall("e:EventData/e:Data", ns)]
        data = dict(fields)
        raw = "\n".join((name + "=" if name else "") + value for name, value in fields if value)
        if number == 300:
            if "office" not in source.casefold() or not re.search(
                    r'\b(powerpoint|powerpnt\.exe)\b', raw, re.I):
                return None
            level = "错误" if (system.findtext("e:Level", "", ns) in ("1", "2")
                             or _classify(0, 0, "", [raw])) else "警告"
        else:
            if events.SOURCES.get(number) != source:
                return None
            name = data.get("AppName") or data.get("P1") or fields[0][1]
            if ntpath.basename(name).casefold() != OFFICE_EXECUTABLE:
                return None
            level = "警告" if number == 1001 else "错误"
        pid = data.get("ProcessId") or data.get("FaultingProcessId") or ""
        pid = int(pid, 0) if re.fullmatch(r"(?:0[xX][a-fA-F\d]+|[1-9]\d*)", pid) else None
        created = data.get("ProcessCreationTime", "")
        start = ((int(created, 0) - 116444736000000000) / 1e7
                 if re.fullmatch(r"0[xX][a-fA-F\d]+|[1-9]\d*", created) else None)
        report = events.identifier(data.get("IntegratorReportId") or data.get("ReportId"))
        return ApplicationEntry(at, source, number, record, pid, report, raw, level, start)
    except (AttributeError, ET.ParseError, IndexError, OSError, OverflowError, TypeError, ValueError):
        return None


def process_start(pid):
    try:
        proc = psutil.Process(pid)
        if proc.name().casefold() == OFFICE_EXECUTABLE:
            return proc.create_time()
    except (OSError, psutil.Error):
        pass
    return None


def existing_instance():
    # A single existing instance may receive the launch before COM is available.
    # This is only a candidate, never proof of document ownership.
    session_of = ctypes.windll.kernel32.ProcessIdToSessionId
    current = ctypes.c_ulong()
    other = ctypes.c_ulong()
    if not session_of(os.getpid(), ctypes.byref(current)):
        return None
    found = []
    for proc in psutil.process_iter(["name"]):
        if (proc.info["name"] or "").casefold() != OFFICE_EXECUTABLE:
            continue
        if session_of(proc.pid, ctypes.byref(other)) and other.value == current.value:
            born = process_start(proc.pid)
            if born is not None:
                found.append((proc.pid, born))
    return found[0] if len(found) == 1 else None


class Scope:
    """A launch PID may forward to another instance. Do not infer file ownership."""
    def __init__(self, target, since):
        self.target = target
        self.since = since
        self.pids = {}
        self.reports = set()
        self.host = None
        self.prior = None
        self.launched = threading.Event()
        self.lock = threading.Lock()

    def bind(self, pid, born, confirmed=False):
        with self.lock:
            self.pids[pid] = born
            if confirmed:
                self.host = pid

    def event_scope(self, entry):
        if entry.timestamp < self.since:
            return None
        evidence = path_evidence(entry.text, self.target)
        if evidence is None:
            return None
        with self.lock:
            if entry.pid:
                born = self.pids.get(entry.pid)
                if born is None or entry.timestamp < born:
                    return None
                if self.prior == entry.pid and self.host not in (None, entry.pid):
                    return None
                if entry.created is not None and abs(entry.created - born) > .01:
                    return None
                current = process_start(entry.pid)
                if current is not None and current != born:
                    return None
                if entry.report:
                    self.reports.add(entry.report)
                return evidence
            if entry.report in self.reports:
                return "报告 ID 匹配 · " + evidence
            if entry.number == 300 or evidence == "原文含目标路径":
                return "无目标 PID · " + evidence
        return None

    def dialog_scope(self, pid, text):
        evidence = path_evidence(text, self.target)
        if evidence is None:
            return None
        born = process_start(pid)
        if born is None:
            return None
        with self.lock:
            if self.prior == pid and self.host not in (None, pid):
                return None
            if pid in self.pids:
                return evidence if self.pids[pid] == born else None
            if evidence == "原文含目标路径":
                return evidence
        return None


def watch_events(scope, stop, ready, log):
    def status(text):
        log("信息" if "已订阅" in text else "警告", "事件订阅", text)
        ready.set()

    def receive(entry):
        while not scope.launched.wait(.08):
            if stop.is_set():
                return
        evidence = scope.event_scope(entry)
        if evidence:
            when = datetime.fromtimestamp(entry.timestamp).astimezone().isoformat(timespec="milliseconds")
            log(entry.level, "Application",
                f"{entry.source}  ID={entry.number}  Record={entry.record}  "
                f"PID={entry.pid or '?'}  {evidence}\n事件时间 {when}\n{entry.text}")

    try:
        events.subscribe(stop, receive, status, query=QUERY, parse=parse_entry)
    finally:
        ready.set()


def dialog_reader(scope, stop, ready, log):
    labels = OfficeLabels()
    baseline = {(h, p) for h, p, _, _ in _native_dialogs()}
    seen = {}
    ready.set()
    while not scope.launched.wait(.05):
        if stop.is_set():
            return
    while not stop.is_set():
        dialogs = _native_dialogs()
        visible = {(h, p) for h, p, _, _ in dialogs}
        baseline.intersection_update(visible)
        labels.visible(dialogs)
        seen = {key: value for key, value in seen.items() if key in visible}
        for hwnd, pid, title, lines in dialogs:
            key = hwnd, pid
            if key in baseline:
                continue
            if not lines and (not title or "powerpoint" in title.casefold()):
                lines = labels.labels(hwnd, pid)
            body = "\n".join(lines)
            if seen.get(key) == (title, body):
                continue
            seen[key] = title, body
            evidence = scope.dialog_scope(pid, title + "\n" + body)
            if not evidence:
                continue
            error = _classify(hwnd, pid, title, lines)
            log("错误" if error else "提示", "Office 对话框",
                f"PID={pid}  HWND=0x{hwnd:X}  {evidence}\n{title}\n{body or '正文尚未取得'}")


def documents(app, target):
    """Only return fields from a presentation matched by absolute path."""
    for name in ("Presentations", "ProtectedViewWindows"):
        collection = getattr(app, name)
        for i in range(1, collection.Count + 1):
            item = collection.Item(i)
            protected = name == "ProtectedViewWindows"
            deck = item.Presentation if protected else item
            if not same_document(deck.FullName, target):
                continue
            state = "受保护的视图" if protected else "编辑窗口"
            yield f"{state} · 已核对完整路径"
            if not protected:
                yield f"幻灯片总数={deck.Slides.Count}  ReadOnly={deck.ReadOnly}"
            return


def slideshow(app, target):
    shows = app.SlideShowWindows
    for i in range(1, shows.Count + 1):
        show = shows.Item(i)
        if same_document(show.Presentation.FullName, target):
            view = show.View
            return f"正在放映 · 第 {view.Slide.SlideIndex} 页  View.State={view.State}"
    return None


def observe(scope):
    import win32com.client
    import win32process
    app = win32com.client.GetActiveObject(POWERPOINT_PROGID)
    pid = win32process.GetWindowThreadProcessId(int(app.HWND))[1]
    born = process_start(pid)
    if born is None:
        raise ValueError("自动化窗口未确认属于 POWERPNT.EXE")
    for state in documents(app, scope.target):
        scope.bind(pid, born, confirmed=True)
        yield pid, "文档", state
    show = slideshow(app, scope.target)
    if show:
        scope.bind(pid, born, confirmed=True)
        yield pid, "放映", show


def watch_com(scope, stop, log):
    import pythoncom
    pythoncom.CoInitialize()
    previous = {}
    failure = None
    try:
        while not stop.is_set():
            now = {}
            try:
                for pid, category, value in observe(scope):
                    key = (pid, category, "详情" if value.startswith("幻灯片总数=") else "状态")
                    now[key] = value
                    if previous.get(key) != value:
                        log("信息", "PowerPoint COM", f"PID={pid}  {value}")
                        previous[key] = value
                for pid, category, _ in previous.keys() - now.keys():
                    if category == "放映":
                        log("信息", "PowerPoint COM", f"PID={pid}  当前未检测到目标放映")
                if previous and not now:
                    log("提示", "PowerPoint COM", "本次查询未见目标课件，继续监听。")
                previous = now
                failure = None
            except Exception as exc:
                # An unavailable ROT or rejected read does not mean the deck failed.
                detail = error_detail(exc)
                if failure != detail:
                    log("警告", "COM 读取", "暂未取得完整状态 · " + detail)
                    failure = detail
            stop.wait(.55)
    finally:
        pythoncom.CoUninitialize()
