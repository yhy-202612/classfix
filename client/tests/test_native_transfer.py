import http.client
import json
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import quote, urlsplit

from evetech.native_transfer import NativeTransferSession, validate_filename


class NativeTransferHttpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.session = NativeTransferSession(bind_address="127.0.0.1", receive_root=Path(self.tmp.name))
        self.session.start()
        self.addCleanup(self.session.stop)
        self.port = self.session.port
        self.host = f"127.0.0.1:{self.port}"

    def request(self, method, path, body=None, headers=None, cookie=None, csrf=None, origin=None, host=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        outgoing = {"Host": host or self.host}
        if cookie:
            outgoing["Cookie"] = cookie
        if csrf:
            outgoing["X-EveTech-CSRF"] = csrf
        if origin is not None:
            outgoing["Origin"] = origin
        if headers:
            outgoing.update(headers)
        connection.request(method, path, body=body, headers=outgoing)
        response = connection.getresponse()
        data = response.read()
        result = response.status, data, {key: value for key, value in response.getheaders()}
        connection.close()
        return result

    def pair(self):
        token = urlsplit(self.session.pair_url).fragment
        status, body, headers = self.request(
            "POST", "/api/pair", json.dumps({"token": token}).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200, body)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        return cookie, json.loads(body)["csrf"]

    def test_root_pair_and_auth(self):
        status, body, headers = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("EveTech 文件传输", body.decode("utf-8"))
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.request("GET", "/", host="evil.example")[0], 403)
        self.assertEqual(self.request("GET", "/api/state")[0], 401)
        self.assertEqual(self.request("POST", "/api/pair", b'{"token":"wrong"}',
                                      {"Content-Type": "application/json"})[0], 403)

        cookie, csrf = self.pair()
        status, body, _headers = self.request("GET", "/api/state", cookie=cookie)
        self.assertEqual(status, 200)
        state = json.loads(body)
        self.assertEqual(state["csrf"], csrf)
        self.assertEqual(self.request("GET", "/api/state", cookie="evetech_transfer=wrong")[0], 401)
        self.assertEqual(self.request("POST", "/api/pair", b'{"token":"again"}',
                                      {"Content-Type": "application/json"})[0], 403)

    def test_upload_and_download_roundtrip(self):
        cookie, csrf = self.pair()
        shared = Path(self.tmp.name) / "共享 文件.txt"
        shared.write_bytes(b"from-pc")
        record = self.session.add_file(shared)

        name = "中文 空格 😀.txt"
        status, body, _headers = self.request(
            "POST", "/api/upload?name=" + quote(name), b"from-phone",
            {"Content-Type": "application/octet-stream"}, cookie=cookie, csrf=csrf,
        )
        self.assertEqual(status, 200, body)
        uploaded = json.loads(body)
        self.assertEqual(uploaded["name"], name)
        stored = Path(self.session.incoming_dir) / name
        self.assertEqual(stored.read_bytes(), b"from-phone")

        status, body, _headers = self.request(
            "POST", "/api/upload?name=" + quote(name), b"second",
            {"Content-Type": "application/octet-stream"}, cookie=cookie, csrf=csrf,
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["name"], "中文 空格 😀 (1).txt")
        self.assertFalse(list(Path(self.session.incoming_dir).glob("*.part")))

        status, body, headers = self.request("GET", "/api/file/" + record["id"], cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(body, b"from-pc")
        self.assertIn("attachment;", headers["Content-Disposition"])
        self.assertIn("filename*=UTF-8''", headers["Content-Disposition"])
        self.assertEqual(self.request("GET", "/api/file/" + record["id"])[0], 401)
        self.assertEqual(self.request("GET", "/api/file/..%2f..", cookie=cookie)[0], 404)

    def test_tracked_download_reports_progress_and_completion(self):
        cookie, _csrf = self.pair()
        shared = Path(self.tmp.name) / "下载进度.bin"
        shared.write_bytes(b"x" * 4096)
        record = self.session.add_file(shared)
        token = "ab" * 16
        status, body, _headers = self.request(
            "GET", f"/api/file/{record['id']}?track={token}", cookie=cookie,
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, shared.read_bytes())
        tracked = self.session.state_payload()["downloads"]
        item = next(entry for entry in tracked if entry["token"] == token)
        self.assertEqual((item["state"], item["sent"], item["size"]), ("done", 4096, 4096))
        self.assertEqual(self.session.snapshot()["active_downloads"], [])

    def test_download_progress_clamps_bytes_and_clears_active_list(self):
        token = "cd" * 16
        self.session.begin_download("课件.bin", 1000, token)
        self.session.progress_download(token, 250)
        active = self.session.snapshot()["active_downloads"]
        self.assertEqual(len(active), 1)
        self.assertEqual((active[0]["token"], active[0]["sent"], active[0]["size"]),
                         (token, 250, 1000))
        self.assertEqual(self.session.state_payload()["downloads"][0]["sent"], 250)
        self.session.progress_download(token, 99999)
        self.assertEqual(self.session.snapshot()["active_downloads"][0]["sent"], 1000)
        self.session.finish_download(token, False)
        self.assertEqual(self.session.snapshot()["active_downloads"], [])
        self.assertEqual(self.session.state_payload()["downloads"][0]["state"], "stopped")

    def test_upload_rejects_bad_names_traversal_csrf_and_limits(self):
        cookie, csrf = self.pair()
        for name in ("../evil.txt", "a/b.txt", "a\\b.txt", "C:\\evil.txt", "NUL.txt",
                     "CON", "trailing.", "trailing ", "bad\x01name", "a" * 201, ".hidden"):
            status, body, _headers = self.request(
                "POST", "/api/upload?name=" + quote(name), b"x",
                {"Content-Type": "application/octet-stream"}, cookie=cookie, csrf=csrf,
            )
            self.assertEqual(status, 400, (name, body))
        self.assertEqual(self.request(
            "POST", "/api/upload?name=ok.txt", b"x", {"Content-Type": "application/octet-stream"},
            cookie=cookie,
        )[0], 403)
        self.assertEqual(self.request(
            "POST", "/api/upload?name=ok.txt", b"x", {"Content-Type": "application/octet-stream"},
            cookie=cookie, csrf=csrf, origin="http://evil.example",
        )[0], 403)
        self.assertEqual(self.request(
            "POST", "/api/upload?name=ok.txt", b"x", {"Content-Type": "application/octet-stream"},
            cookie=cookie, csrf=csrf, host="evil.example",
        )[0], 403)
        self.assertEqual(self.request(
            "POST", "/api/upload?name=ok.txt", b"x", {"Content-Type": "text/plain"},
            cookie=cookie, csrf=csrf,
        )[0], 400)

        limited_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(limited_tmp.cleanup)
        limited = NativeTransferSession(bind_address="127.0.0.1", receive_root=Path(limited_tmp.name),
                                        max_file_bytes=8, max_session_bytes=12)
        limited.start()
        self.addCleanup(limited.stop)
        port = limited.port
        host = f"127.0.0.1:{port}"
        token = urlsplit(limited.pair_url).fragment
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("POST", "/api/pair", json.dumps({"token": token}).encode(),
                           {"Host": host, "Content-Type": "application/json"})
        response = connection.getresponse()
        body = response.read()
        limited_cookie = {k: v for k, v in response.getheaders()}["Set-Cookie"].split(";", 1)[0]
        limited_csrf = json.loads(body)["csrf"]
        connection.close()

        def upload(payload):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            connection.request("POST", "/api/upload?name=ok.bin", payload, {
                "Host": host, "Content-Type": "application/octet-stream",
                "Cookie": limited_cookie, "X-EveTech-CSRF": limited_csrf,
            })
            response = connection.getresponse()
            data = response.read()
            status = response.status
            connection.close()
            return status, data

        self.assertEqual(upload(b"123456789")[0], 413)
        self.assertEqual(upload(b"1234567890")[0], 413)
        self.assertEqual(upload(b"12345678")[0], 200)
        self.assertEqual(upload(b"12345")[0], 413)
        self.assertFalse(list(Path(limited.incoming_dir).glob("*.part")))

    def test_idle_expiry_methods_and_idempotent_stop(self):
        now = [100.0]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        session = NativeTransferSession(bind_address="127.0.0.1", receive_root=Path(tmp.name),
                                        idle_seconds=10, clock=lambda: now[0])
        session.start()
        port = session.port
        token = urlsplit(session.pair_url).fragment
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("POST", "/api/pair", json.dumps({"token": token}).encode(),
                           {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
        response = connection.getresponse()
        response.read()
        cookie = {k: v for k, v in response.getheaders()}["Set-Cookie"].split(";", 1)[0]
        connection.close()
        now[0] = 111.0
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("GET", "/api/state", headers={"Host": f"127.0.0.1:{port}", "Cookie": cookie})
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 410)
        connection.close()
        self.assertTrue(session.snapshot()["expired"])
        session.stop()
        session.stop()
        self.assertFalse(session.running)
        self.assertFalse(list(Path(session.incoming_dir).glob("*.part")))

    def test_partial_upload_is_cleaned_on_stop(self):
        cookie, csrf = self.pair()
        import socket
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        request = (
            "POST /api/upload?name=partial.bin HTTP/1.0\r\n"
            f"Host: {self.host}\r\n"
            "Content-Type: application/octet-stream\r\n"
            f"Cookie: {cookie}\r\n"
            f"X-EveTech-CSRF: {csrf}\r\n"
            "Content-Length: 1000000\r\n\r\n"
        ).encode()
        sock.sendall(request + b"partial")
        time.sleep(0.1)
        self.session.stop()
        sock.close()
        self.assertFalse(self.session.running)
        self.assertFalse(list(Path(self.session.incoming_dir).glob("*.part")))


class NativeTransferPolicyTest(unittest.TestCase):
    def test_validate_filename_keeps_unicode_and_rejects_windows_aliases(self):
        self.assertEqual(validate_filename("课堂 视频.mp4"), "课堂 视频.mp4")
        for name in ("CON", "con.txt", "NUL", "COM1.mov", "LPT9", "..", "C:evil",
                     "a\u0000b", "a/b", "a\\b", "x.", "x "):
            with self.assertRaises(ValueError):
                validate_filename(name)

    def test_mode_normalisation_and_qr_image(self):
        from evetech.ui.file_transfer import transfer_mode
        from evetech.ui.qr import qr_image

        self.assertEqual(transfer_mode(None), "native")
        self.assertEqual(transfer_mode("invalid"), "native")
        self.assertEqual(transfer_mode("wechat"), "wechat")
        image = qr_image("http://192.168.1.8:12345/#token")
        self.assertFalse(image.isNull())
        self.assertGreater(image.width(), 100)
        self.assertEqual(image.pixelColor(0, 0).name(), "#ffffff")


class FakeNativeSession:
    instances = []

    def __init__(self, bind_address="127.0.0.1", receive_root=None):
        self.bind_address = bind_address
        self.incoming_dir = Path(receive_root or tempfile.mkdtemp(prefix="evetech-native-")) / "session"
        self.incoming_dir.mkdir(parents=True, exist_ok=True)
        self.started = False
        self.stopped = False
        self.uploads = False
        self.paired = False
        self.added = []
        self.downloads = []
        self._pair_url = f"http://{bind_address}:43210/#test-token"
        FakeNativeSession.instances.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    @property
    def has_active_uploads(self):
        return self.uploads

    @property
    def pair_url(self):
        return "" if self.stopped else self._pair_url

    def add_file(self, path):
        self.added.append(path)
        return {"id": "0000000000000000", "name": Path(path).name, "size": 1}

    def snapshot(self):
        return {
            "running": self.started and not self.stopped,
            "paired": self.paired,
            "pair_url": self.pair_url,
            "url": self.pair_url.split("#", 1)[0],
            "incoming_dir": str(self.incoming_dir),
            "outgoing": [],
            "incoming": [],
            "active_uploads": [],
            "active_downloads": list(self.downloads),
            "paired_address": "",
            "expired": False,
        }


class TransferPageModeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from unittest.mock import Mock, patch
        from evetech.app import create_window

        FakeNativeSession.instances = []
        self.wechat = []

        def create_wechat(hwnd, report):
            session = Mock()
            session.report = report
            session.origin = "https://filehelper.weixin.qq.com"
            session.retried = False
            self.wechat.append(session)
            return session

        self.enterContext(patch("evetech.ui.file_transfer.NativeTransferSession", FakeNativeSession))
        self.enterContext(patch("evetech.ui.file_transfer.TransferSession", side_effect=create_wechat))
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.win = create_window(Path(self.tmp), offline=True)
        self.addCleanup(self.win.close)
        self.page = self.win.pages["transfer"][0]
        self.page.address_provider = lambda: [("Wi-Fi", "192.168.1.8")]
        self.win.show()
        self.app.processEvents()

    def pump(self):
        for _ in range(3):
            self.app.processEvents()

    def test_native_is_default_and_does_not_construct_wechat(self):
        self.win.navigate("transfer")
        self.pump()
        self.assertEqual(self.page.mode, "native")
        self.assertEqual(len(FakeNativeSession.instances), 1)
        native = FakeNativeSession.instances[0]
        self.assertTrue(native.started)
        self.assertFalse(self.wechat)
        self.assertTrue(self.page.qr_label.isVisible())
        self.assertIn("#test-token", self.page.native_url.text())
        self.assertTrue(self.page.native_stop.isVisible())

    def test_switching_modes_stops_old_backend_and_persists(self):
        self.win.navigate("transfer")
        self.pump()
        first = FakeNativeSession.instances[0]
        self.page.set_mode("wechat")
        self.pump()
        self.assertTrue(first.stopped)
        self.assertEqual(len(self.wechat), 1)
        self.assertEqual(self.page.mode, "wechat")
        self.assertEqual(self.win.settings_values["transfer_mode"], "wechat")
        self.page.set_mode("native")
        self.pump()
        self.assertEqual(len(FakeNativeSession.instances), 2)
        self.assertIsNot(self.page.native, first)
        self.assertTrue(FakeNativeSession.instances[1].started)

    def test_leaving_page_stops_native_session(self):
        self.win.navigate("transfer")
        self.pump()
        native = FakeNativeSession.instances[0]
        self.win.navigate("history")
        self.pump()
        self.assertTrue(native.stopped)
        self.assertIsNone(self.page.native)

    def test_saved_wechat_choice_is_restored(self):
        self.page.set_mode("wechat", persist=True, start=False)
        from evetech.app import create_window
        second = create_window(Path(self.tmp), offline=True)
        self.addCleanup(second.close)
        self.assertEqual(second.pages["transfer"][0].mode, "wechat")

    def test_declining_switch_keeps_active_native_upload(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox

        self.win.navigate("transfer")
        self.pump()
        native = FakeNativeSession.instances[0]
        native.uploads = True
        with patch("evetech.ui.file_transfer.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.No) as question:
            self.page.wechat_mode_button.click()
        self.pump()
        question.assert_called_once()
        self.assertEqual(self.page.mode, "native")
        self.assertFalse(native.stopped)
        self.assertFalse(self.wechat)

    def test_native_panel_shows_phone_download_progress(self):
        self.win.navigate("transfer")
        self.pump()
        native = FakeNativeSession.instances[0]
        native.downloads = [{"token": "ab" * 16, "name": "课件.zip", "size": 1000,
                             "sent": 250, "state": "downloading"}]
        self.page._render_native()
        self.assertFalse(self.page.native_download_progress.isHidden())
        self.assertEqual(self.page.native_download_progress.value(), 25)
        self.assertIn("课件.zip", self.page.native_download_status.text())
        self.assertIn("25%", self.page.native_download_status.text())
        native.downloads = [{"token": "ab" * 16, "name": "课件.zip", "size": 1000,
                             "sent": 650, "state": "downloading"}]
        self.page._render_native()
        self.assertEqual(self.page.native_download_progress.value(), 65)
        native.downloads = []
        self.page._render_native()
        self.assertTrue(self.page.native_download_progress.isHidden())
