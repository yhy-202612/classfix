import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from evetech.app import create_window
from evetech.transfer import SITE, TransferSession, load_sdk, official_url
from evetech.ui.workspace import Workspace


class TransferPolicyTest(unittest.TestCase):
    def test_slow_sdk_does_not_block_gui_and_late_results_are_ignored(self):
        app = QApplication.instance() or QApplication([])
        loop = QEventLoop()
        gate = threading.Event()
        worker = []
        main = threading.get_ident()
        ready = []
        loader = Mock()
        session = TransferSession(510, Mock())
        session._handler = lambda name, callback: callback

        def prepare():
            worker.append(threading.get_ident())
            if not gate.wait(3):
                raise TimeoutError()
            return Mock(), loader

        def create(*args):
            ready.append(threading.get_ident())
            loop.quit()

        loader.CreateCoreWebView2EnvironmentWithOptions.side_effect = create
        deadline = QTimer(singleShot=True)
        deadline.timeout.connect(loop.quit)
        deadline.start(5000)
        with patch("evetech.transfer.os", SimpleNamespace(name="nt", environ={"LOCALAPPDATA": "."})), \
             patch("evetech.transfer.prepare_sdk", prepare):
            session.start()
            QTimer.singleShot(0, gate.set)
            loop.exec()
        self.assertEqual(len(worker), 1)
        self.assertNotEqual(worker[0], main)
        self.assertEqual(ready, [main])
        session.close()
        session._sdk_ready((Mock(), loader))
        session._sdk_failed("error")
        loader.CreateCoreWebView2EnvironmentWithOptions.assert_called_once()
        session.report.assert_not_called()

    def test_only_official_page_in_trusted_area(self):
        for url in (SITE, SITE + "?a=b", "https://filehelper.weixin.qq.com:443/path"):
            self.assertTrue(official_url(url))
        for url in ("http://filehelper.weixin.qq.com/", SITE.replace(".com", ".com.site"),
                    SITE.replace(".com", ".com@site"), "javascript:alert(1)", "file:///a",
                    "https://szfilehelper.weixin.qq.com.evil.org/", "https://szfilehelper.weixin.qq.com:444",
                    "https://szfilehelper.weixin.qq.com@evil.org/", "https://weixin.qq.com/",
                    "//filehelper.weixin.qq.com", "https://[", SITE.replace(".com", ".com:91")):
            self.assertFalse(official_url(url), url)

    def test_private_controller_and_no_privileged_bridge(self):
        session = TransferSession(510, Mock())
        session.sdk = Mock()
        env, controller = Mock(), Mock()
        session._handler = lambda name, fn: fn
        session._environment(0, env)
        options = env.QueryInterface.return_value.CreateCoreWebView2ControllerOptions.return_value
        self.assertTrue(options.IsInPrivateModeEnabled)
        env.QueryInterface.return_value.CreateCoreWebView2ControllerWithOptions.assert_called_once_with(
            510, options, session._created)
        web = controller.QueryInterface.return_value.CoreWebView2
        web.QueryInterface.return_value.Profile.IsInPrivateModeEnabled = True
        session._created(0, controller)
        web.Navigate.assert_called_once_with(SITE)
        self.assertFalse(web.Settings.IsWebMessageEnabled)
        self.assertFalse(web.Settings.AreHostObjectsAllowed)
        self.assertFalse(web.add_WebMessageReceived.called)
        external = SimpleNamespace(uri="https://example.org/", IsUserInitiated=True)
        session._starting(web, external)
        self.assertTrue(external.Cancel)
        session._popup(web, external)
        self.assertTrue(external.Handled)
        web.Navigate.assert_called_once_with(SITE)
        session.close()
        session.close()
        controller.QueryInterface.return_value.Close.assert_called_once()
        late = Mock()
        session._created(0, late)
        late.Close.assert_called_once()

    def test_refuse_nonprivate_controller(self):
        session = TransferSession(510, Mock())
        session.sdk = Mock()
        controller = Mock()
        web = controller.QueryInterface.return_value.CoreWebView2
        web.QueryInterface.return_value.Profile.IsInPrivateModeEnabled = False
        session._created(0, controller)
        session.report.assert_called_once_with(session, "runtime")
        web.Navigate.assert_not_called()

    def test_failed_page_is_not_a_login_and_download_keeps_page(self):
        session = TransferSession(510, Mock())
        session.sdk = Mock(COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED=14)
        source, args = SimpleNamespace(Source=SITE), Mock(IsSuccess=True)
        args.QueryInterface.return_value.HttpStatusCode = 403
        session._completed(source, args)
        session.report.assert_called_once_with(session, "network")
        session.report.reset_mock()
        args.QueryInterface.return_value.HttpStatusCode = 200
        session._completed(source, args)
        args.IsSuccess = False
        args.WebErrorStatus = 14
        session._completed(source, args)
        self.assertEqual([c.args[1] for c in session.report.call_args_list], ["ready", "cancelled"])

    def test_redirect_and_stale_navigation(self):
        session = TransferSession(510, Mock())
        web = SimpleNamespace(Source=SITE)
        for nav_id in (1, 1, 2):
            session._starting(web, SimpleNamespace(uri=SITE, NavigationId=nav_id))
        session._completed(web, SimpleNamespace(NavigationId=1))
        self.assertEqual([c.args[1] for c in session.report.call_args_list], ["navigating"] * 2)

    def _login(self):
        session = TransferSession(510, Mock())
        session.sdk = Mock()
        session._handler = lambda name, fn: fn
        session.web = Mock(Source=SITE)
        return session

    def _samples(self, session, samples):
        with patch("evetech.transfer.monotonic") as clock:
            for timestamp, state in samples:
                clock.return_value = timestamp
                session.web.ExecuteScript.side_effect = lambda script, done: done(0, state)
                session.check_login()

    def test_regional_login_redirect_keeps_private_session_and_origin(self):
        session = self._login()
        web = session.web
        region = "https://szfilehelper.weixin.qq.com"
        for url in (SITE, region + ":443/login?example=1"):
            args = SimpleNamespace(uri=url, NavigationId=3)
            session._starting(web, args)
            self.assertFalse(args.Cancel)
        web.Source = region + "/?example=1"
        completed = Mock(IsSuccess=True, NavigationId=3)
        completed.QueryInterface.return_value.HttpStatusCode = 200
        session._completed(web, completed)
        self.assertEqual(session.origin, region)
        self.assertEqual([c.args[1] for c in session.report.call_args_list], ["navigating", "ready"])
        self._samples(session, [(i, "1") for i in range(16)])
        session.recover_login()
        web.Navigate.assert_called_once_with(region + "/")
        self.assertIs(session.web, web)

    def test_in_place_spinner_recovers_once_without_changing_controller(self):
        session = self._login()
        web = session.web
        samples = [(1.5 * i, "1") for i in range(11)]
        self._samples(session, samples[:-1])
        session.report.assert_not_called()
        self._samples(session, samples[-1:])
        session.report.assert_called_once_with(session, "stalled")
        session.recover_login()
        web.Navigate.assert_called_once_with(SITE)
        self.assertIs(web, session.web)
        complete = Mock(IsSuccess=True)
        complete.QueryInterface.return_value.HttpStatusCode = 200
        session._completed(web, complete)
        self._samples(session, samples)
        session.recover_login()
        session.report.assert_called_with(session, "retry_failed")
        web.Navigate.assert_called_once()

    def test_no_reload_on_scan_wait_cancellation_sleep_or_active_editor(self):
        session = self._login()
        self._samples(session, [(i, "0") for i in range(25)])
        self._samples(session, [(i, "1") for i in range(25, 39)])
        self._samples(session, [(39, "0"), (40, "1"), (180, "1"), (181, "2")])
        session.report.assert_called_once_with(session, "editor")
        calls = session.web.ExecuteScript.call_count
        self._samples(session, [(i, "1") for i in range(182, 205)])
        self.assertEqual(session.web.ExecuteScript.call_count, calls)
        session.web.Navigate.assert_not_called()

    def test_probe_is_single_flight_origin_bound_and_invalidated_on_navigation(self):
        session = self._login()
        web = session.web
        web.Source = "https://example.org/"
        session.check_login()
        web.ExecuteScript.assert_not_called()
        web.Source = SITE
        session.check_login()
        session.check_login()
        web.ExecuteScript.assert_called_once()
        old_callback = web.ExecuteScript.call_args.args[1]
        session._starting(web, SimpleNamespace(uri=SITE, NavigationId=2))
        old_callback(0, "2")
        session.report.assert_called_once_with(session, "navigating")
        session.close()
        old_callback(0, "1")
        session.recover_login()
        web.Navigate.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows WebView2 SDK")
    def test_sdk_callbacks_and_late_environment(self):
        session = TransferSession(1, Mock())
        session.sdk, session.loader = load_sdk()
        self.assertEqual(session.sdk.tagRECT(0, 0, 640, 480).right, 640)
        checked = Mock()
        session._handler("ExecuteScriptCompletedHandler", checked).QueryInterface(
            session.sdk.ICoreWebView2ExecuteScriptCompletedHandler).Invoke(0, "1")
        checked.assert_called_once_with(0, "1")
        name = "CreateCoreWebView2EnvironmentCompletedHandler"
        callback = session._handler(name, session._environment)
        invoke = callback.QueryInterface(getattr(session.sdk, "ICoreWebView2" + name)).Invoke
        invoke(0, None)
        session.report.assert_called_once_with(session, "runtime")
        session.close()
        invoke(0, None)
        session.report.assert_called_once()


class TransferPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.created = []
        def create(hwnd, report):
            session = Mock()
            session.report = report
            session.origin = SITE.rstrip("/")
            session.retried = False
            self.created.append(session)
            return session
        self.enterContext(patch("evetech.ui.file_transfer.TransferSession", side_effect=create))
        base = self.enterContext(tempfile.TemporaryDirectory())
        self.win = create_window(Path(base), offline=True)
        self.addCleanup(self.win.close)
        self.page = self.win.pages["transfer"][0]
        # The product default is now the native LAN mode; these tests keep
        # covering the selectable WeChat backend explicitly.
        self.page.set_mode("wechat", persist=False, start=False)
        self.win.show()
        self.app.processEvents()

    def test_first_frame_is_loading_and_end_cancels_queued_open(self):
        self.win.navigate("transfer")
        self.assertIn("正在连接", self.page.message.text())
        self.page.end_session()
        self.app.processEvents()
        self.assertFalse(self.created)
        self.assertIn("已结束", self.page.message.text())

    def test_synchronous_start_failure_does_not_start_twice(self):
        def fail(hwnd, report):
            raise OSError("unavailable")

        with patch("evetech.ui.file_transfer.TransferSession", side_effect=fail) as factory:
            self.win.navigate("transfer")
            self.app.processEvents()
            factory.assert_called_once()
            self.assertIn("无法启动", self.page.message.text())

    def test_explicit_module_open_then_hide_and_return(self):
        modules = self.win.navigate("modules")
        self.app.processEvents()
        self.assertFalse(self.created)
        next(b for b in modules.findChildren(QPushButton) if b.accessibleName() == "打开文件传输").click()
        self.app.processEvents()
        first, = self.created
        first.start.assert_called_once()
        first.report(first, "ready")
        self.app.processEvents()
        self.assertTrue(self.page.host.isVisible())
        self.win.hide()
        first.close.assert_called_once()
        self.win.show()
        self.app.processEvents()
        self.assertIsNot(self.page.session, first)
        self.page.finish.click()
        self.assertIsNone(self.page.session)
        self.assertFalse(self.page.host.isVisible())

    def test_glass_switch_and_late_callback(self):
        prefs = self.win.pages["settings"][0]
        glass = QWidget()
        self.win.surfaces.addWidget(glass)
        self.enterContext(patch.object(prefs, "using_web", return_value=True))
        self.enterContext(patch.object(prefs, "controls_painted", True))
        self.enterContext(patch.object(prefs, "controls_view", glass))
        self.enterContext(patch.object(prefs, "controls_bridge", Mock()))
        prefs.select_surface()
        self.win.set_rail_modules(["aid", "transfer", "account"])
        ws = Workspace(self.win, Mock())
        self.win.navigate("aid")
        ws.snapshot()
        self.win.navigate("account")
        crossing = ws.snapshot()["crossing"]
        self.assertNotIn("transfer", crossing)
        self.assertFalse(self.created)
        self.win.navigate("transfer")
        self.assertIn("正在连接", self.page.message.text())
        self.app.processEvents()
        self.assertTrue(self.page.isVisible())
        first, = self.created
        self.assertEqual(self.page.host.size(), self.page.stack.contentsRect().size())
        state = ws.snapshot()
        self.assertNotIn("page", state)
        self.assertFalse(state["crossing"])
        self.win.navigate("history")
        self.assertTrue(glass.isVisible())
        first.close.assert_called_once()
        self.win.navigate("transfer")
        self.app.processEvents()
        first.report(first, "ready")
        self.app.processEvents()
        self.assertFalse(self.page.host.isVisible())
        self.assertIsNot(self.page.session, first)

    def test_stalled_login_and_manual_browser_handoff(self):
        self.win.navigate("transfer")
        self.app.processEvents()
        session, = self.created
        with patch("evetech.ui.file_transfer.QDesktopServices.openUrl", side_effect=[False, True]) as launch:
            session.report(session, "ready")
            self.app.processEvents()
            self.assertTrue(self.page.browser.isVisible())
            self.assertFalse(self.page.deadline.isActive())
            session.report(session, "navigating")
            self.app.processEvents()
            self.assertTrue(self.page.deadline.isActive())
            session.report(session, "cancelled")
            self.app.processEvents()
            self.assertFalse(self.page.deadline.isActive())
            session.report(session, "navigating")
            self.app.processEvents()
            self.page.deadline.timeout.emit()
            self.assertIn("继续等待", self.page.footer.text())
            launch.assert_not_called()
            self.page.browser.click()
            session.close.assert_not_called()
            self.assertIn(SITE, self.page.footer.text())
            self.page.browser.click()
            self.assertEqual(launch.call_args.args[0].toString(), SITE)
            session.close.assert_called_once()
            self.assertFalse(self.page.browser.isVisible())
            self.assertIn("重新扫码", self.page.hint.text())

    def test_in_place_login_monitor_follows_visible_session(self):
        self.win.navigate("transfer")
        self.app.processEvents()
        session, = self.created
        session.retried = False
        session.report(session, "ready")
        self.app.processEvents()
        self.assertTrue(self.page.login_check.isActive())
        self.page.login_check.timeout.emit()
        session.check_login.assert_called_once()
        session.report(session, "stalled")
        self.app.processEvents()
        session.recover_login.assert_called_once()
        self.assertFalse(self.page.login_check.isActive())
        session.close.assert_not_called()
        session.report(session, "ready")
        session.report(session, "editor")
        self.app.processEvents()
        self.assertFalse(self.page.login_check.isActive())
        self.page.retry.click()
        session.report(session, "stalled")
        self.app.processEvents()
        self.created[-1].recover_login.assert_not_called()

    def test_repeat_stall_shows_new_qr_option_without_a_refresh_loop(self):
        self.win.navigate("transfer")
        self.app.processEvents()
        session, = self.created
        session.report(session, "ready")
        session.report(session, "retry_failed")
        self.app.processEvents()
        self.assertFalse(self.page.login_check.isActive())
        self.assertFalse(self.page.deadline.isActive())
        self.assertIn("新二维码", self.page.hint.text())
        session.close.assert_called_once()
        self.assertEqual(len(self.created), 1)
        self.page.retry.click()
        self.assertEqual(len(self.created), 2)

    def test_timeout_retry_and_explicit_fallback(self):
        with patch("evetech.ui.file_transfer.QDesktopServices.openUrl", return_value=True) as launch:
            self.win.navigate("transfer")
            self.app.processEvents()
            self.page.deadline.timeout.emit()
            self.assertTrue(self.page.external.isVisible())
            launch.assert_not_called()
            self.page.external.click()
            self.assertEqual(launch.call_args.args[0].toString(), SITE)
            self.page.retry.click()
            self.assertEqual(len(self.created), 2)
            self.assertTrue(self.page.deadline.isActive())
            self.assertFalse(self.page.external.isVisible())
