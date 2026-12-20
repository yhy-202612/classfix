"""Silent PowerPoint monitoring and evidence-based media checks."""

import ctypes
import sys
import threading
from ctypes import wintypes
from dataclasses import dataclass, replace
from pathlib import Path
from time import time

import psutil

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from .audio import read_system_volume
from .flow import standard_video
from .layered import PlaybackFailure
from .media_trace import powerpoint_target
from .model import Check
from .powerpoint_errors import OfficeLabels, read_powerpoint_errors
from .presentation_names import PRESENTATION_HOST_PROCESSES, PRESENTATION_PROGIDS, WPS_PROGIDS
from .pptx import find_ffprobe, probe_asset, read_deck
from .ui.jobs import run_job


@dataclass(frozen=True)
class MediaProblem:
    slide: int
    category_title: str
    detail: str
    powerpoint_error: str = ""
    presentation: str = ""
    api_error: str = ""
    action: str = ""
    open_failure: bool = False


def _scan_presentation(path, ffprobe_setting=""):
    """Read one saved Open XML presentation without changing it."""
    deck_path = Path(path)
    deck = read_deck(deck_path)
    if deck.check.status == "problem":
        return [], set(), {}
    video_slides = {media.slide for media in deck.media}
    # 可按页播放的本地媒体：内嵌视频或仍存在的本地链接。
    slides_media = {}
    for media in deck.media:
        if media.availability == "present" and media.location in ("embedded", "linked"):
            slides_media.setdefault(media.slide, []).append(media)
    probe = find_ffprobe(ffprobe_setting)
    problems = set()
    evidence = {}
    probed = {}
    for media in deck.media:
        checks = evidence.setdefault(media.slide, [])
        refs = {
            ("linked", "present"): ("ok", "外部链接存在。"),
            ("embedded", "present"): ("ok", "在课件内找到嵌入视频。"),
        }
        status, description = refs.get((media.location, media.availability),
                                       ("problem" if media.availability == "missing" else "unknown",
                                        media.state_text))
        reference = Check("media_reference", "PPTX 视频引用", status, description)
        if reference not in checks:
            checks.append(reference)
        if media.availability == "missing":
            title = {"linked": "外部视频链接失效", "embedded": "嵌入视频缺失",
                     "broken": "课件视频引用损坏"}[media.location]
            problems.add(MediaProblem(media.slide, title, f"{media.state_text}：{media.name}"))
            continue
        if media.availability == "unreadable":
            problems.add(MediaProblem(media.slide, "视频路径无法读取", f"{media.state_text}：{media.name}"))
            continue
        if media.availability != "present" or not probe:
            if media.availability == "present" and not probe:
                check = Check("media_encoding", "FFprobe 编码检测", "unknown", "未找到 FFprobe。")
                if check not in checks:
                    checks.append(check)
            continue
        asset = (media.location, media.target)
        if asset not in probed:
            probed[asset] = probe_asset(deck_path, media, probe, background=True)
        result = probed[asset]
        if result.state in ("ok", "partial"):
            video = " / ".join(result.video) or "无视频轨"
            audio = " / ".join(result.audio) or "无音轨"
            encoding = Check("media_encoding", "FFprobe 编码检测",
                             "ok" if result.state == "ok" and standard_video(result) else "warning",
                             f"视频 {video} · 音频 {audio} · 容器 {result.container or '未知'}。")
        else:
            encoding = Check("media_encoding", "FFprobe 编码检测", "unknown", result.detail)
        if encoding not in checks:
            checks.append(encoding)
        if result.state in ("failed", "unreadable"):
            problems.add(MediaProblem(media.slide, "媒体无法读取", f"{media.name} · {result.detail}"))
        elif result.state in ("ok", "partial") and not result.video:
            problems.add(MediaProblem(media.slide, "未检测到视频轨", f"{media.name} · {result.detail}"))
        elif result.state in ("ok", "partial") and not standard_video(result):
            video = " / ".join(result.video)
            audio = " / ".join(result.audio) or "无音轨"
            detail = (f"{media.name} · 容器：{result.container or '未知'}，视频：{video}，音频：{audio}。"
                      "与推荐组合有差异，需在本机试播。")
            problems.add(MediaProblem(media.slide, "视频兼容性风险", detail))
        elif result.state == "partial":
            problems.add(MediaProblem(media.slide, "媒体解析异常", f"{media.name} · {result.detail}"))
    ordered = sorted(problems, key=lambda item: (item.slide, item.category_title, item.detail))
    return ordered, video_slides, evidence, slides_media


def inspect_presentation_details(path, ffprobe_setting=""):
    problems, slides, _evidence, _media = _scan_presentation(path, ffprobe_setting)
    return problems, slides


def inspect_presentation(path, ffprobe_setting=""):
    problems, _video_slides = inspect_presentation_details(path, ffprobe_setting)
    return problems


def _collection_item(collection, index):
    item = getattr(collection, "Item", None)
    return item(index) if callable(item) else collection(index)


def _presentation_key(path):
    return str(path).replace("\\", "/").casefold()


def _window_location(window):
    for name in ("HWND", "Hwnd"):
        try:
            return int(getattr(window, name))
        except Exception:
            pass
    try:
        return (float(window.Left), float(window.Top), float(window.Width), float(window.Height))
    except Exception:
        return 0


def _movie_shapes(slide):
    try:
        shapes = slide.Shapes
        count = int(shapes.Count)
    except Exception:
        return ()
    movies = []
    for index in range(1, count + 1):
        try:
            shape = _collection_item(shapes, index)
            if int(shape.Type) == 16 and int(shape.MediaType) == 3:
                movies.append(int(shape.Id))
        except Exception:
            continue
    return movies


def _process_for_show(location):
    if sys.platform != "win32":
        return None
    if isinstance(location, int) and location:
        pid = wintypes.DWORD()
        get_pid = ctypes.windll.user32.GetWindowThreadProcessId
        get_pid.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        get_pid.restype = wintypes.DWORD
        if get_pid(location, ctypes.byref(pid)):
            return powerpoint_target(pid.value)
        return None
    # Older Office builds expose window geometry but no HWND. Require one
    # unique PowerPoint process in our interactive session in that case.
    candidates = session_powerpoint_pids()
    return powerpoint_target(candidates[0]) if candidates and len(candidates) == 1 else None


def session_powerpoint_pids():
    if sys.platform != "win32":
        return None
    import os
    session_of = ctypes.windll.kernel32.ProcessIdToSessionId
    own = wintypes.DWORD()
    if not session_of(os.getpid(), ctypes.byref(own)):
        return None
    try:
        candidates = []
        for process in psutil.process_iter(["name"]):
            if (process.info["name"] or "").casefold() not in PRESENTATION_HOST_PROCESSES:
                continue
            other = wintypes.DWORD()
            if session_of(process.pid, ctypes.byref(other)) and other.value == own.value:
                candidates.append(process.pid)
        return tuple(sorted(candidates))
    except (OSError, psutil.Error):
        return None


def _active_presentation_application():
    """Connect to a running PowerPoint or WPS Presentation instance."""
    from comtypes.client import GetActiveObject

    last_error = None
    for progid in PRESENTATION_PROGIDS:
        try:
            return GetActiveObject(progid, dynamic=True), progid
        except Exception as error:
            last_error = error
    if last_error is not None:
        raise last_error
    raise OSError("未找到 PowerPoint 或 WPS 演示的自动化接口")


def _presentation_vendor(application, progid):
    from .preflight import com_server_path, looks_like_wps

    try:
        path = str(getattr(application, "Path", "") or "")
    except Exception:
        path = ""
    try:
        server = com_server_path(progid)
    except Exception:
        server = None
    if progid in WPS_PROGIDS or looks_like_wps(path) or (not path and looks_like_wps(server)):
        return "wps"
    return "powerpoint" if (path or server is not None) else "unknown"


def _active_presentation_path(application):
    try:
        active = str(application.ActivePresentation.FullName)
        if Path(active).is_absolute():
            return active
    except Exception:
        pass
    return ""


class PowerPointWatcher(QObject):
    media_problem = Signal(object, object)
    low_volume = Signal(int, int, bool, object)
    playback_ok = Signal()
    status = Signal(str)
    monitoring_changed = Signal(bool)
    playback_failure = Signal(object)
    media_record = Signal(object)
    dialog_error = Signal(object)
    processes_changed = Signal(object)
    _process_snapshot = Signal(object, object)
    _dialogs_changed = Signal(object, object)
    slideshow_changed = Signal(bool)
    video_available = Signal(int, str, object)
    presentation_changed = Signal(str, int)

    def __init__(self, ffprobe_setting, threshold=25, parent=None, interval=900):
        super().__init__(parent)
        self.ffprobe_setting = ffprobe_setting
        self.threshold = threshold
        self.enabled = True
        self._seen_files = {}
        self._video_slides = {}
        self._media_evidence = {}
        self._slide_media = {}
        self._video_announced = set()
        self._pending = set()
        self._announced = set()
        self._playback_key = None
        self._low_volume_active = False
        self._audio_snapshot = (None, None)
        self._volume_announced = set()
        self._visible_powerpoint_errors = set()
        self._visible_dialog_errors = set()
        self._player_page = None
        self._player_states = {}
        self.show_location = 0
        self.slideshow_active = False
        self.current_presentation = ""
        self.current_slide = 0
        self._com_initialized = False
        self._known_pids = None
        self.timer = QTimer(self)
        self.timer.setInterval(interval)
        self.timer.timeout.connect(self.poll)
        self._scan_stop = None
        self._process_snapshot.connect(self._receive_processes, Qt.ConnectionType.QueuedConnection)
        self._dialogs_changed.connect(self._receive_dialogs, Qt.ConnectionType.QueuedConnection)

    def _ensure_com(self):
        if sys.platform != "win32" or self._com_initialized:
            return
        try:
            import comtypes
            comtypes.CoInitialize()
            self._com_initialized = True
        except (ImportError, OSError):
            pass

    def start(self):
        self.timer.start()
        self._start_error_scan()
        self.monitoring_changed.emit(True)
        # The first timer tick runs after the window has painted. Importing
        # comtypes and touching Office COM here used to block the very first
        # frame of the application.

    def stop(self):
        self.timer.stop()
        self._stop_error_scan()
        self.processes_changed.emit(None)
        self._playback_key = None
        self._low_volume_active = False
        self._volume_announced.clear()
        self._visible_powerpoint_errors.clear()
        self._visible_dialog_errors.clear()
        self._player_states.clear()
        self._player_page = None
        self._known_pids = None
        self.show_location = 0
        self._set_slideshow(False)
        self._set_presentation("", 0)
        self.playback_ok.emit()
        self.monitoring_changed.emit(False)

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if self.enabled:
            self.start()
        else:
            self.stop()

    def set_threshold(self, value):
        self.threshold = max(1, min(80, int(value)))

    def suppress_current_playback(self):
        self._low_volume_active = False

    def _set_slideshow(self, active):
        if self.slideshow_active != active:
            self.slideshow_active = active
            self.slideshow_changed.emit(active)

    def _set_presentation(self, path, slide):
        """对外公布当前放映的课件与页码，供「PPT 跟踪」等页面汇总操作。"""
        path = str(path or "")
        slide = int(slide or 0)
        if (path, slide) != (self.current_presentation, self.current_slide):
            self.current_presentation = path
            self.current_slide = slide
            self.presentation_changed.emit(path, slide)

    def current_deck(self):
        return self.current_presentation, self.current_slide

    def _start_error_scan(self):
        if self._scan_stop is not None or sys.platform != "win32":
            return
        stop = self._scan_stop = threading.Event()
        threading.Thread(target=self._scan_errors, args=(stop,),
                         name="EveTech PowerPoint errors", daemon=True).start()

    def _stop_error_scan(self):
        if self._scan_stop is not None:
            self._scan_stop.set()
            self._scan_stop = None

    def _scan_errors(self, stop):
        # Modal startup errors may be the only sign of PowerPoint. Never wait
        # for a presentation, a COM connection or the next slide poll. Queue
        # transitions in order so a short-lived dialog isn't overwritten.
        labels = OfficeLabels()
        previous = ()
        last_pids = object()
        while not stop.is_set():
            pids = session_powerpoint_pids()
            if pids != last_pids:
                self._process_snapshot.emit(stop, pids)
                last_pids = pids
            try:
                current = read_powerpoint_errors(labels) if pids != () else ()
            except Exception:
                current = previous
            if current != previous and not stop.is_set():
                self._dialogs_changed.emit(stop, current)
                previous = current
            stop.wait(0.4)

    @Slot(object, object)
    def _receive_processes(self, stop, pids):
        if self._scan_stop is stop and not stop.is_set() and self.enabled:
            self._known_pids = pids
            self.processes_changed.emit(pids)
            if pids == ():
                self._set_slideshow(False)
                self._set_presentation("", 0)

    @Slot(object, object)
    def _receive_dialogs(self, stop, errors):
        if self._scan_stop is not stop or stop.is_set() or not self.enabled:
            return
        self._report_dialog_errors(errors)
        self._report_media_errors(self.show_location, errors)

    def poll(self):
        if not self.enabled or sys.platform != "win32":
            return
        if self._known_pids == () and not self.slideshow_active:
            # The scanner already confirmed that Office/WPS is not running.
            # Do not import COM or probe automation every 900 ms while idle.
            self.show_location = 0
            self._set_slideshow(False)
            self._set_presentation("", 0)
            self._update_volume(None, 0)
            self._volume_announced.clear()
            self._player_states.clear()
            self._player_page = None
            self.status.emit("正在等待 PowerPoint 或 WPS 演示启动")
            return
        self._ensure_com()
        if not self.slideshow_active and any(e.open_failure for e in self._visible_dialog_errors):
            # Starting Office can block automation while its dialog is modal.
            # The independent scanner will release this gate when it closes.
            self.status.emit("PowerPoint 打开课件遇到问题，详见诊断记录")
            return
        try:
            powerpoint, progid = _active_presentation_application()
        except Exception as exc:
            hr = getattr(exc, "hresult", None)
            detail = f"0x{hr & 0xffffffff:08X}" if isinstance(hr, int) else type(exc).__name__
            status = f"PowerPoint 自动化接口未连接（{detail}）"
            try:
                from .preflight import wps_running
                if wps_running():
                    status = "WPS 演示正在运行，但未连接到其放映自动化接口；请用人工确认画面"
            except Exception:
                pass
            self.status.emit(status)
            self.show_location = 0
            self._set_slideshow(False)
            self._set_presentation("", 0)
            self._update_volume(None, 0)
            self._volume_announced.clear()
            self._player_states.clear()
            self._player_page = None
            return
        vendor = _presentation_vendor(powerpoint, progid)
        label = "WPS 演示" if vendor == "wps" else "PowerPoint"
        location = 0
        status = f"正在监视 {label}"
        try:
            location = self._inspect_slide_shows(powerpoint)
        except Exception:
            status = f"{label} 放映状态暂不可读"
            if vendor == "wps":
                self._set_slideshow(False)
                self._set_presentation(_active_presentation_path(powerpoint), 0)
                self._update_volume(None, 0)
                self._volume_announced.clear()
                self._video_announced.clear()
                self._player_states.clear()
                self._player_page = None
        try:
            self._queue_open_presentations(powerpoint)
        except Exception:
            if status == f"正在监视 {label}":
                status = f"{label} 课件列表暂不可读"
        self.show_location = location
        self.status.emit(status)

    def _report_dialog_errors(self, errors):
        current = set()
        for error in errors:
            if error.media or error in current:
                continue
            current.add(error)
            if error not in self._visible_dialog_errors:
                self.dialog_error.emit(error)
                problem = MediaProblem(0, error.title, error.cause or "检测到 PowerPoint 报错对话框。",
                                       error.text, action=error.action, open_failure=error.open_failure)
                self.media_problem.emit(problem, error.hwnd)
        self._visible_dialog_errors = current

    def _report_media_errors(self, location, errors):
        visible = {error for error in errors if error.media}
        new_errors = visible - self._visible_powerpoint_errors
        if new_errors:
            target = _process_for_show(location) if location and self._playback_key else None
            for error in errors:
                if error not in new_errors:
                    continue
                new_errors.remove(error)
                # Native dialogs do not identify the page that raised them.
                same_show = target is not None and target.pid == error.pid
                name = Path(self._playback_key[0]).name if same_show else ""
                detail = "检测到 PowerPoint 的媒体错误对话框。"
                problem = MediaProblem(0, error.title, detail, error.text, presentation=name)
                self.media_problem.emit(problem, location if same_show else error.hwnd)
                if same_show:
                    self.playback_failure.emit(PlaybackFailure(
                        time(), 0, detail, target, powerpoint_error=error.text, presentation=name))
                else:
                    self.media_record.emit(problem)
        self._visible_powerpoint_errors = visible

    def _queue_open_presentations(self, powerpoint):
        presentations = powerpoint.Presentations
        open_paths = set()
        for index in range(1, int(presentations.Count) + 1):
            presentation = _collection_item(presentations, index)
            try:
                path = Path(str(presentation.FullName))
                if not path.is_file():
                    continue
                signature = (path.stat().st_mtime_ns, path.stat().st_size)
            except (OSError, ValueError, TypeError):
                continue
            key = _presentation_key(path)
            open_paths.add(key)
            # FFprobe and extraction are the costly part. Finish one deck
            # before starting another on a classroom computer.
            if self._seen_files.get(key) == signature or self._pending:
                continue
            self._pending.add(key)
            setting = self.ffprobe_setting()
            run_job(lambda source=path, configured=setting: _scan_presentation(source, configured),
                    lambda result, source=key, stamp=signature: self._scan_finished(source, stamp, result),
                    lambda _error, source=key: self._scan_failed(source))
        for key in tuple(self._seen_files):
            if key not in open_paths:
                self._seen_files.pop(key, None)
                self._video_slides.pop(key, None)
                self._media_evidence.pop(key, None)
                self._slide_media.pop(key, None)
                self._announced = {item for item in self._announced if item[0] != key}

    def _scan_finished(self, source, signature, result):
        self._pending.discard(source)
        if not self.enabled:
            return
        self._seen_files[source] = signature
        if len(result) == 4:
            problems, video_slides, evidence, slides_media = result
        else:
            problems, video_slides, evidence = result
            slides_media = {}
        key = _presentation_key(source)
        self._video_slides[key] = set(video_slides)
        self._slide_media[key] = {slide: tuple(items) for slide, items in slides_media.items()}
        self._media_evidence[source] = evidence
        for problem in problems:
            key = (source, problem)
            if key not in self._announced:
                self._announced.add(key)
                observed = replace(problem, presentation=Path(source).name)
                self.media_record.emit(observed)
                self.media_problem.emit(observed, self.show_location)

    def _scan_failed(self, source):
        self._pending.discard(source)

    def _inspect_slide_shows(self, powerpoint):
        windows = powerpoint.SlideShowWindows
        window_count = int(windows.Count)
        self._set_slideshow(window_count > 0)
        if not window_count:
            # An editing window can exist without any slide show.
            path = ""
            try:
                active = str(powerpoint.ActivePresentation.FullName)
                if Path(active).is_absolute():
                    path = active
            except Exception:
                pass
            self._set_presentation(path, 0)
            self._volume_announced.clear()
            self._video_announced.clear()
            self._player_states.clear()
            self._player_page = None
            self._update_volume(None, 0)
            return 0
        for window_index in range(1, window_count + 1):
            try:
                window = _collection_item(windows, window_index)
                view = window.View
                slide = view.Slide
                slide_number = int(slide.SlideIndex)
                try:
                    presentation = _presentation_key(slide.Parent.FullName)
                except Exception:
                    presentation = _presentation_key(window.Presentation.FullName)
            except Exception:
                continue
            location = _window_location(window)
            page = (presentation, slide_number)
            self._set_presentation(presentation, slide_number)
            if self._player_page != page:
                self._player_states.clear()
                self._player_page = page
            movies = _movie_shapes(slide)
            cached_video = slide_number in self._video_slides.get(presentation, ())
            self._update_volume(page if movies or cached_video else None, location)
            if movies or cached_video:
                self._offer_video(page, slide_number, location)
            for shape_id in movies:
                self._check_player(view, shape_id, page, location)
            return location
        return 0

    def _offer_video(self, page, slide_number, location):
        """Offer the current slide's playable media once per page and show session."""
        if page in self._video_announced:
            return
        media = self._slide_media.get(page[0], {}).get(slide_number, ())
        if not media:
            return
        self._video_announced.add(page)
        self.video_available.emit(slide_number, page[0], media[0])

    def _check_player(self, view, shape_id, page, location):
        previous_state = self._player_states.get(shape_id)
        try:
            state = int(view.Player(shape_id).State)
        except Exception as error:
            hresult = getattr(error, "hresult", None)
            if previous_state in (0, 1) and isinstance(hresult, int):
                code = hresult & 0xFFFFFFFF
                # Busy/disconnected COM and missing optional members are not
                # evidence of a playback failure.
                if code not in (0x80010001, 0x8001010A, 0x80010108, 0x800706BA, 0x800706BE,
                                0x80020003, 0x80020006):
                    self._player_states[shape_id] = None
                    self._report_player_problem(page, location,
                                                "播放或暂停后读取 PowerPoint 播放器状态失败。",
                                                f"0x{code:08X}")
            return
        self._player_states[shape_id] = state
        if state == 3 and previous_state in (0, 1):
            self._report_player_problem(page, location,
                                        "PowerPoint 播放器在播放或暂停后转为未就绪，具体原因待确认。")

    def _report_player_problem(self, page, location, detail, api_error=""):
        name = Path(page[0]).name
        problem = MediaProblem(page[1], "PowerPoint 播放状态异常", detail,
                               presentation=name, api_error=api_error)
        self.media_problem.emit(problem, location)
        checks = tuple(self._media_evidence.get(page[0], {}).get(page[1], ()))
        self.playback_failure.emit(PlaybackFailure(time(), page[1], detail, _process_for_show(location),
                                                   api_error=api_error, file_checks=checks,
                                                   volume=self._audio_snapshot[0], muted=self._audio_snapshot[1],
                                                   presentation=name))

    def _update_volume(self, page, location):
        if page != self._playback_key:
            if self._low_volume_active:
                self._low_volume_active = False
                self.playback_ok.emit()
            self._playback_key = page
        if page is None:
            self._audio_snapshot = (None, None)
            return
        volume, muted = read_system_volume()
        self._audio_snapshot = (volume, muted)
        if volume is None or muted is None:
            return
        if muted or volume < self.threshold:
            if page not in self._volume_announced:
                self._volume_announced.add(page)
                self._low_volume_active = True
                self.low_volume.emit(page[1], volume, muted, location)
        elif self._low_volume_active:
            self._low_volume_active = False
            self.playback_ok.emit()

    def shutdown(self):
        self.stop()
        if self._com_initialized:
            try:
                import comtypes
                comtypes.CoUninitialize()
            except (ImportError, OSError):
                pass
            self._com_initialized = False


def screen_for_window(app, location):
    if isinstance(location, tuple) and len(location) == 4:
        from PySide6.QtCore import QPoint
        left, top, width, height = location
        screen = app.screenAt(QPoint(round(left + width / 2), round(top + height / 2)))
        if screen:
            return screen
    elif location:
        rectangle = wintypes.RECT()
        if ctypes.windll.user32.GetWindowRect(location, ctypes.byref(rectangle)):
            from PySide6.QtCore import QPoint
            point = QPoint((rectangle.left + rectangle.right) // 2,
                           (rectangle.top + rectangle.bottom) // 2)
            screen = app.screenAt(point)
            if screen:
                return screen
    return app.primaryScreen()
