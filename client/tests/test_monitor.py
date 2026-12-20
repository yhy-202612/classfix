import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt, QLockFile
from PySide6.QtWidgets import QApplication

from evetech.app import wire_monitor_popups
from evetech.instance import SingleInstance
from evetech.monitor import MediaProblem, PowerPointWatcher, inspect_presentation
from evetech.powerpoint_errors import PowerPointError
from evetech.monitor import _scan_presentation
from evetech.pptx import Probe, read_deck
from evetech.startup import set_startup
from PySide6.QtTest import QTest

from evetech.ui.overlay import FormatPopup, MediaAlerts, VideoOffers, VideoOfferPopup, VolumePopup
from evetech.ui.popup_stack import PopupStack
from test_pptx import make_deck


class Collection:
    def __init__(self, *items):
        self.items = items
        self.Count = len(items)

    def Item(self, index):
        return self.items[index - 1]


class Value:
    def __init__(self, **values):
        self.__dict__.update(values)


class View:
    def __init__(self, slide, state):
        self.Slide = slide
        self.state = state

    def Player(self, _shape_id):
        return Value(State=self.state)


class UnavailablePlayerView(View):
    def Player(self, _shape_id):
        raise RuntimeError("player is unavailable before the video is clicked")


class MonitorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def watcher_for_state(self, player_state):
        presentation = Value(FullName="C:/lesson.pptx")
        shape = Value(Type=16, MediaType=3, Id=42)
        slide = Value(SlideIndex=7, Parent=presentation, Shapes=Collection(shape))
        window = Value(View=View(slide, player_state), HWND=0)
        powerpoint = Value(SlideShowWindows=Collection(window))
        watcher = PowerPointWatcher(lambda: "", interval=60000)
        self.addCleanup(watcher.shutdown)
        return watcher, powerpoint

    def test_start_does_not_poll_before_the_first_timer_tick(self):
        watcher = PowerPointWatcher(lambda: "", interval=60000)
        self.addCleanup(watcher.shutdown)
        with patch.object(watcher, "poll") as poll, patch.object(watcher, "_start_error_scan"):
            watcher.start()
            poll.assert_not_called()

    def test_idle_poll_skips_com_when_scanner_sees_no_presentation(self):
        watcher = PowerPointWatcher(lambda: "", interval=60000)
        self.addCleanup(watcher.shutdown)
        watcher._known_pids = ()
        with patch.object(watcher, "_ensure_com") as ensure, \
             patch("evetech.monitor._active_presentation_application") as active:
            watcher.poll()
        ensure.assert_not_called()
        active.assert_not_called()

    def test_playing_video_with_low_volume_requests_overlay(self):
        watcher, powerpoint = self.watcher_for_state(0)
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        with patch("evetech.monitor.read_system_volume", return_value=(12, False)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [(7, 12, False, 0)])

    def test_entering_video_slide_while_muted_requests_overlay_once(self):
        watcher, powerpoint = self.watcher_for_state(3)
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [(7, 0, True, 0)])

    def test_video_shape_still_triggers_when_powerpoint_player_is_unavailable(self):
        watcher, powerpoint = self.watcher_for_state(3)
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        powerpoint.SlideShowWindows.Item(1).View = UnavailablePlayerView(slide, 3)
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [(7, 0, True, 0)])

    def test_scanned_video_page_is_fallback_when_slideshow_exposes_no_media_shape(self):
        watcher, powerpoint = self.watcher_for_state(3)
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        slide.Shapes = Collection()
        watcher._video_slides["c:/lesson.pptx"] = {7}
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [(7, 0, True, 0)])

    def test_same_page_keeps_volume_popup_when_live_video_shape_becomes_available(self):
        watcher, powerpoint = self.watcher_for_state(0)
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        shapes, slide.Shapes = slide.Shapes, Collection()
        watcher._video_slides["c:/lesson.pptx"] = {7}
        showing, hides = [], []
        watcher.low_volume.connect(lambda *items: showing.append(items))
        watcher.playback_ok.connect(lambda: hides.append(1))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
            slide.Shapes = shapes
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(showing, [(7, 0, True, 0)])
        self.assertEqual(hides, [])

    def test_media_warning_stacks_without_closing_the_volume_control(self):
        watcher, powerpoint = self.watcher_for_state(0)
        stack = PopupStack(self.app)
        self.addCleanup(stack.deleteLater)
        alerts = MediaAlerts(self.app, stack)
        volume = VolumePopup(self.app, stack)
        self.addCleanup(volume.close)
        wire_monitor_popups(watcher, alerts, volume)
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        watcher._scan_finished("c:/lesson.pptx", (1, 1), (
            [MediaProblem(8, "外部视频链接失效", "找不到原始视频")], {7, 8}, {}))
        warning = next(popup for popup in stack.placements if isinstance(popup, FormatPopup))
        self.addCleanup(warning.close)
        QTest.qWait(680)
        self.assertTrue(volume.isVisible())
        self.assertTrue(warning.isVisible())
        self.assertLess(volume.geometry().bottom(), warning.y())
        self.assertIn("外部视频链接失效", warning.title.text())
        watcher.playback_ok.emit()
        self.assertTrue(volume.isVisible())
        volume.dismiss()
        self.assertFalse(volume.isVisible())
        self.assertTrue(warning.isVisible())

    def test_native_error_keeps_literal_text_without_inventing_a_slide(self):
        watcher, _ = self.watcher_for_state(3)
        received = []
        watcher.media_problem.connect(lambda problem, _location: received.append(problem))
        errors = (PowerPointError(0, 55, "PowerPoint 媒体报错", "无法播放媒体。", "", True),)
        watcher._report_media_errors(0, errors)
        watcher._report_media_errors(0, errors)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].slide, 0)
        self.assertEqual(received[0].powerpoint_error, "无法播放媒体。")

    def test_non_media_dialog_reports_once_then_reports_again_after_close(self):
        watcher, _ = self.watcher_for_state(3)
        dialogs, popups, playback = [], [], []
        watcher.dialog_error.connect(dialogs.append)
        watcher.media_problem.connect(lambda problem, hwnd: popups.append((problem, hwnd)))
        watcher.playback_failure.connect(playback.append)
        error = PowerPointError(10, 55, "PowerPoint 保存或导出错误", "无法保存。\n磁盘错误。", "另存一份。")
        watcher._report_dialog_errors((error, error))
        watcher._report_dialog_errors((error,))
        self.assertEqual(dialogs, [error])
        self.assertEqual(len(popups), 1)
        problem, hwnd = popups[0]
        self.assertEqual((problem.slide, problem.powerpoint_error, hwnd), (0, error.text, 10))
        watcher._report_dialog_errors(())
        watcher._report_dialog_errors((error,))
        self.assertEqual(dialogs, [error, error])
        self.assertEqual(playback, [])

    def test_dialog_transitions_survive_before_com_is_ready_and_stop_invalidates_them(self):
        watcher = PowerPointWatcher(lambda: "", interval=60000)
        self.addCleanup(watcher.shutdown)
        dialogs, popups = [], []
        watcher.dialog_error.connect(dialogs.append)
        watcher.media_problem.connect(lambda problem, hwnd: popups.append((problem, hwnd)))
        error = PowerPointError(10, 55, "课件打开失败", "无法读取课件。", "检查副本。",
                                cause="原因待核实", open_failure=True)
        stop = watcher._scan_stop = threading.Event()
        with patch("evetech.monitor.read_powerpoint_errors", side_effect=[(error,), (error,), ()]), \
             patch.object(stop, "wait") as wait:
            wait.side_effect = lambda _seconds: stop.set() if wait.call_count == 3 else None
            watcher._scan_errors(stop)
        # Stale packets from a stopped monitor are never displayed.
        self.app.processEvents()
        self.assertEqual(popups, [])
        token = watcher._scan_stop = threading.Event()
        watcher._dialogs_changed.emit(token, (error,))
        watcher._dialogs_changed.emit(token, (error,))
        watcher._dialogs_changed.emit(token, ())
        self.app.processEvents()
        self.assertEqual(dialogs, [error])
        self.assertEqual(popups[0][0].detail, error.cause)
        self.assertEqual(popups[0][0].action, error.action)
        self.assertTrue(popups[0][0].open_failure)
        self.assertFalse(watcher._visible_dialog_errors)

    def test_non_video_page_of_same_deck_never_triggers(self):
        watcher, powerpoint = self.watcher_for_state(3)
        powerpoint.SlideShowWindows.Item(1).View.Slide.Shapes = Collection()
        watcher._video_slides["c:/lesson.pptx"] = {9}  # 视频在第 9 页，当前停在第 7 页
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [])

    def test_video_page_of_another_deck_never_triggers(self):
        watcher, powerpoint = self.watcher_for_state(3)
        powerpoint.SlideShowWindows.Item(1).View.Slide.Shapes = Collection()
        watcher._video_slides["d:/another-lesson.pptx"] = {3}  # 另一个课件有视频，但没在放映
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [])

    def test_low_volume_overlay_hides_when_moving_to_normal_volume(self):
        watcher, powerpoint = self.watcher_for_state(3)
        received, hides = [], []
        watcher.low_volume.connect(lambda *items: received.append(items))
        watcher.playback_ok.connect(lambda: hides.append(1))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(len(received), 1)
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        slide.Shapes = Collection()
        slide.SlideIndex = 8
        with patch("evetech.monitor.read_system_volume", return_value=(60, False)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(len(hides), 1)

    def test_low_volume_overlay_hides_when_next_video_page_has_normal_volume(self):
        # 换到另一张「也有视频」的页面时不能把 _low_volume_active 直接清零，
        # 否则音量已正常也不会隐藏上一页的提示。
        watcher, powerpoint = self.watcher_for_state(3)
        received, hides = [], []
        watcher.low_volume.connect(lambda *items: received.append(items))
        watcher.playback_ok.connect(lambda: hides.append(1))
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(len(received), 1)
        powerpoint.SlideShowWindows.Item(1).View.Slide.SlideIndex = 8
        with patch("evetech.monitor.read_system_volume", return_value=(60, False)):
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(len(hides), 1)
        self.assertEqual(len(received), 1)

    def test_same_video_page_warns_only_once_while_slideshow_runs(self):
        watcher, powerpoint = self.watcher_for_state(3)
        received = []
        watcher.low_volume.connect(lambda *items: received.append(items))
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        shapes = slide.Shapes
        with patch("evetech.monitor.read_system_volume", return_value=(0, True)):
            watcher._inspect_slide_shows(powerpoint)   # 第 7 页：提示一次
            watcher._inspect_slide_shows(powerpoint)   # 同页重复轮询：不再提示
            slide.Shapes = Collection()
            slide.SlideIndex = 8                       # 翻到无视频页
            watcher._inspect_slide_shows(powerpoint)
            slide.Shapes = shapes
            slide.SlideIndex = 7                       # 回到第 7 页，仍不应重复提示
            watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received, [(7, 0, True, 0)])

    def test_not_ready_player_reports_exact_slide(self):
        watcher, powerpoint = self.watcher_for_state(1)
        received = []
        watcher.media_problem.connect(lambda problem, _location: received.append(problem))
        watcher._inspect_slide_shows(powerpoint)
        powerpoint.SlideShowWindows.Item(1).View.state = 3
        watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(received[0].slide, 7)
        self.assertEqual(received[0].category_title, "PowerPoint 播放状态异常")
        self.assertEqual(received[0].powerpoint_error, "")

    def test_scan_reports_playable_media_per_slide(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            deck = base / "lesson.pptx"
            make_deck(deck)
            (base / "clip with space.mp4").write_bytes(b"video")
            _problems, slides, _evidence, media = _scan_presentation(deck)
        self.assertEqual(slides, {1, 2})
        self.assertEqual([item.slide for item in media[1]], [1])
        self.assertTrue(all(item.availability == "present" for item in media[1]))
        self.assertEqual([item.slide for item in media[2]], [2])

    def test_video_slide_offers_playback_once_per_page(self):
        watcher, powerpoint = self.watcher_for_state(0)
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        slide.Shapes = Collection()
        with tempfile.TemporaryDirectory() as temporary:
            deck = Path(temporary) / "lesson.pptx"
            make_deck(deck)
            (Path(temporary) / "clip with space.mp4").write_bytes(b"video")
            playable = read_deck(deck).media[0]
            watcher._video_slides["c:/lesson.pptx"] = {7}
            watcher._slide_media["c:/lesson.pptx"] = {7: (playable,)}
            received = []
            watcher.video_available.connect(lambda *items: received.append(items))
            with patch("evetech.monitor.read_system_volume", return_value=(70, False)):
                watcher._inspect_slide_shows(powerpoint)
                watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0][0], 7)
        self.assertEqual(received[0][1], "c:/lesson.pptx")
        self.assertEqual(received[0][2].name, playable.name)

    def test_leaving_and_reentering_the_slideshow_offers_again(self):
        watcher, powerpoint = self.watcher_for_state(0)
        slide = powerpoint.SlideShowWindows.Item(1).View.Slide
        slide.Shapes = Collection()
        with tempfile.TemporaryDirectory() as temporary:
            deck = Path(temporary) / "lesson.pptx"
            make_deck(deck)
            playable = read_deck(deck).media[0]
            watcher._video_slides["c:/lesson.pptx"] = {7}
            watcher._slide_media["c:/lesson.pptx"] = {7: (playable,)}
            received = []
            watcher.video_available.connect(lambda *items: received.append(items))
            with patch("evetech.monitor.read_system_volume", return_value=(70, False)):
                watcher._inspect_slide_shows(powerpoint)
                watcher._inspect_slide_shows(Value(SlideShowWindows=Collection()))
                watcher._inspect_slide_shows(powerpoint)
        self.assertEqual(len(received), 2)

    def test_video_offer_uses_native_player_or_other_app(self):
        stack = PopupStack(self.app)
        self.addCleanup(stack.deleteLater)
        offers = VideoOffers(self.app, stack)
        with tempfile.TemporaryDirectory() as temporary:
            deck = Path(temporary) / "lesson.pptx"
            make_deck(deck)
            media = read_deck(deck).media[0]
            popup = offers.popup
            popup.offer(7, deck, media)
            QTest.qWait(80)
            self.assertTrue(popup.isVisible())
            self.assertIn("第 7 页", popup.title.text())
            self.assertIn(media.name, popup.title.text())
            with patch("evetech.ui.overlay.run_job",
                       side_effect=lambda job, done, failed: done(job())), \
                 patch("evetech.ui.overlay.launch_player") as launch:
                popup.play_requested.emit()
            self.assertEqual(launch.call_count, 1)
            self.assertIn("EveTech 播放器打开", popup.detail.text())
            with patch("evetech.ui.overlay.run_job",
                       side_effect=lambda job, done, failed: done(job())), \
                 patch("evetech.ui.overlay.os.startfile") as startfile:
                popup.other_requested.emit()
            startfile.assert_called_once()
            self.assertEqual(startfile.call_args.args[1], "openas")
            popup.close()

    def test_saved_deck_deduplicates_problems_by_slide(self):
        with tempfile.TemporaryDirectory() as temporary:
            deck = Path(temporary) / "lesson.pptx"
            make_deck(deck)
            with patch("evetech.monitor.find_ffprobe", return_value="ffprobe.exe"), \
                 patch("evetech.monitor.probe_asset", return_value=Probe("ok", "", "avi", "", ("mpeg4",), ("mp3",), ("yuv420p",))):
                problems = inspect_presentation(deck)
            self.assertEqual([(item.slide, item.category_title) for item in problems],
                             [(1, "视频兼容性风险"), (2, "外部视频链接失效")])
            self.assertIn("mpeg4", problems[0].detail)
            self.assertTrue(all(not item.powerpoint_error for item in problems))

    def test_corner_popups_use_required_text_and_volume_control(self):
        stack = PopupStack(self.app)
        self.addCleanup(stack.deleteLater)
        format_popup = FormatPopup(self.app, stack)
        self.addCleanup(format_popup.close)
        format_popup.notify_problem(MediaProblem(5, "不支持的视频格式！", "codec"))
        self.assertEqual(format_popup.title.text(), "不支持的视频格式！ 第5页")
        self.assertEqual(format_popup.windowOpacity(), 1.0)
        lane = stack.lanes[format_popup.screen()]
        # Advance Qt's animation clock directly; a slow frame near the deadline
        # can still report an intermediate position after a fixed wall-clock wait.
        lane.animation.setCurrentTime(lane.animation.duration())
        available = format_popup.screen().availableGeometry()
        margin = lane.MARGIN
        self.assertEqual(format_popup.geometry().right(), available.right() - margin)
        self.assertEqual(format_popup.geometry().bottom(), available.bottom() - margin)
        self.assertTrue(format_popup.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        self.assertTrue(format_popup.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
        background = format_popup.grab().toImage().pixelColor(8, 8)
        self.assertGreater(background.alpha(), 220)
        self.assertLess(background.red(), 30)
        self.assertLess(background.green(), 30)
        self.assertLess(background.blue(), 30)

    def test_per_user_startup_shortcut_can_be_added_and_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            link = Path(temporary) / "EveTech.lnk"
            with patch("evetech.startup.shortcut_path", return_value=link):
                self.assertTrue(set_startup(True))
                self.assertTrue(link.is_file())
                self.assertTrue(set_startup(False))
                self.assertFalse(link.exists())

    def test_single_instance_lock_rejects_second_process_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            name = "EveTech-Test-" + Path(temporary).name
            lock = Path(temporary) / "instance.lock"
            first = SingleInstance(name, lock, lambda _message: None)
            second = SingleInstance(name, lock, lambda _message: None)
            self.assertEqual(first.listen(), "primary")
            self.assertEqual(first.lock.staleLockTime(), 5000)
            # 第二个进程应当「叫醒」既有实例后退出，而不是静默失败
            self.assertEqual(second.listen(), "handoff")
            first.server.close()
            first.lock.unlock()

    def test_replacement_never_terminates_changed_lock_owner(self):
        instance = SingleInstance("EveTech-Test-replace", Path(tempfile.gettempdir()) / "unused.lock",
                                  lambda _message: None)
        expected = (123, 456.0, "EveTech.exe")
        with patch.object(instance, "replacement_candidate", return_value=(123, 457.0, "EveTech.exe")), \
             patch("evetech.instance.psutil.Process") as process:
            self.assertFalse(instance.close_blocking_instance(expected))
            process.assert_not_called()

    def test_replacement_waits_for_selected_process_to_exit(self):
        instance = SingleInstance("EveTech-Test-replace", Path(tempfile.gettempdir()) / "unused.lock",
                                  lambda _message: None)
        expected = (123, 456.0, "EveTech.exe")
        proc = Mock()
        proc.create_time.return_value = expected[1]
        with patch.object(instance, "replacement_candidate", return_value=expected), \
             patch("evetech.instance.psutil.Process", return_value=proc) as process:
            self.assertTrue(instance.close_blocking_instance(expected))
            process.assert_called_once_with(expected[0])
            self.assertEqual(proc.method_calls[-2][0], "terminate")
            proc.wait.assert_called_once_with(timeout=5)

    def test_lock_permission_error_does_not_attempt_instance_handoff(self):
        with tempfile.TemporaryDirectory() as temporary:
            instance = SingleInstance("EveTech-Test-denied", Path(temporary) / "instance.lock", lambda _: None)
            instance.lock = Mock()
            instance.lock.tryLock.return_value = False
            instance.lock.error.return_value = QLockFile.LockError.PermissionError
            with patch("evetech.instance.QLocalSocket") as socket:
                self.assertEqual(instance.listen(), "error")
            self.assertEqual(instance.startup_error, ("lock", "PermissionError"))
            socket.assert_not_called()
            instance.lock.removeStaleLockFile.assert_not_called()

    def test_blocked_lock_reports_instead_of_silent_exit(self):
        """旧版本占着锁、又没有同名本地服务时，必须报 blocked（界面据此提示用户）。"""
        with tempfile.TemporaryDirectory() as temporary:
            name = "EveTech-Test-blocked-" + Path(temporary).name
            lock = Path(temporary) / "instance.lock"
            holder = QLockFile(str(lock))
            self.assertTrue(holder.tryLock(0))
            blocked = SingleInstance(name, lock, lambda _message: None)
            self.assertEqual(blocked.listen(), "blocked")
            self.assertIsNotNone(blocked.lock_owner())
            holder.unlock()
