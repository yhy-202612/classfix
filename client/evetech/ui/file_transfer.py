"""A native page shared by classic and glass navigation."""
from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QProgressBar, QStackedWidget, QVBoxLayout, QWidget

from ..transfer import SITE, TransferSession, official_origin
from .widgets import button, horizontal, label, panel


class BrowserHost(QWidget):
    resized = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class FileTransferPage(QWidget):
    scrolls_internally = True
    status_changed = Signal(object, str)

    def __init__(self):
        super().__init__()
        self.session = None
        self.setObjectName("Page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 16)
        layout.setSpacing(12)
        header = horizontal(8)
        title = QVBoxLayout()
        title.setSpacing(3)
        title.addWidget(label("微信文件传输助手", "heading"))
        self.site_label = label(SITE.rstrip("/"), "small")
        title.addWidget(self.site_label)
        header.addLayout(title, 1)
        self.browser = button("改用浏览器", self.open_external, "secondary")
        self.browser.setToolTip("结束内嵌会话，在系统浏览器重新扫码。请先等待下载完成。")
        header.addWidget(self.browser)
        self.retry = button("重新连接", self.start_session, "secondary")
        self.finish = button("结束会话", self.end_session, "primary")
        header.addWidget(self.retry)
        header.addWidget(self.finish)
        layout.addLayout(header)

        self.stack = QStackedWidget()
        self.notice, box = panel(24, 12)
        self.message = label("", "heading")
        self.hint = label("", "muted")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(180, 5)
        self.external = button("在浏览器打开", self.open_external, "secondary", "arrow")
        box.addStretch()
        for item in (self.message, self.hint, self.progress, self.external):
            box.addWidget(item, alignment=Qt.AlignmentFlag.AlignHCenter)
        box.addStretch()
        self.stack.addWidget(self.notice)
        self.host = BrowserHost()
        self.host.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.host.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.host.resized.connect(self.adjust_browser)
        self.stack.addWidget(self.host)
        layout.addWidget(self.stack, 1)
        self.footer = label("", "small")
        layout.addWidget(self.footer)

        self.login_check = QTimer(self, interval=1500)
        self.login_check.timeout.connect(self._check_login)
        self.deadline = QTimer(self, interval=20000, singleShot=True)
        self.deadline.timeout.connect(self._timeout)
        self.status_changed.connect(self._result, Qt.ConnectionType.QueuedConnection)
        self._notice("closed")

    def _notice(self, state):
        messages = {
            "loading": ("正在连接微信", "稍后请用手机微信扫描页面中的二维码。"),
            "closed": ("本次会话已结束", "点击「重新连接」可换一部手机扫码。"),
            "runtime": ("无法启动内嵌网页", "请安装或更新 Microsoft Edge WebView2 运行时。"),
            "login": ("微信扫码后未能打开", "已尝试在原会话恢复。请点击「重新连接」获取新二维码，或在浏览器中重新扫码。"),
            "network": ("暂时无法打开微信网页", "请检查网络连接，或在浏览器中访问微信文件传输助手。"),
        }
        message, hint = messages[state]
        self.site_label.setText(SITE.rstrip("/"))
        self.browser.hide()
        self.footer.setText("离开页面会关闭内嵌会话，已下载的文件仍保留在电脑上。")
        self.message.setText(message)
        self.hint.setText(hint)
        self.progress.setVisible(state == "loading")
        self.external.setVisible(state in ("runtime", "network", "login"))
        self.finish.setEnabled(self.session is not None)
        self.retry.setEnabled(state != "loading")
        self.stack.setCurrentWidget(self.notice)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._open_if_current)

    def _open_if_current(self):
        if self.session is None and getattr(self.window(), "current_key", None) == "transfer":
            self.start_session()

    def hideEvent(self, event):
        self.end_session()
        super().hideEvent(event)

    def start_session(self):
        if not self.isVisible() or getattr(self.window(), "current_key", None) != "transfer":
            return
        self.end_session()
        try:
            self.session = TransferSession(int(self.host.winId()), self.status_changed.emit)
            self._notice("loading")
            self.deadline.start()
            self.adjust_browser()
            self.session.start()
        except Exception:
            self.end_session("runtime")

    def adjust_browser(self):
        if self.session is not None:
            scale = self.host.devicePixelRatioF()
            try:
                self.session.resize(max(1, round(self.host.width() * scale)),
                                    max(1, round(self.host.height() * scale)))
            except Exception:
                self.end_session("runtime")

    def _check_login(self):
        if self.session is not None and self.stack.currentWidget() is self.host:
            self.session.check_login()

    def _timeout(self):
        if self.stack.currentWidget() is self.host:
            # A slow navigation may still succeed. Never interrupt a download.
            self.footer.setText("微信响应较慢。可以继续等待，或点击「改用浏览器」重新扫码。")
        elif self.session is not None:
            self.end_session("network")

    def _result(self, sender, state):
        if sender is not self.session:
            return
        if state == "editor":
            self.login_check.stop()
            self.footer.setText("请等文件传完再离开页面。已下载的文件会保留在电脑上。")
            return
        if state == "stalled":
            self.login_check.stop()
            self.footer.setText("微信打开时间过长，正在当前会话中重试…")
            self.deadline.start()
            sender.recover_login()
            return
        if state == "retry_failed":
            self.end_session("login")
            return
        if state == "navigating":
            self.login_check.stop()
            if self.stack.currentWidget() is self.host:
                self.deadline.start()
            return
        if state == "cancelled":
            if self.stack.currentWidget() is self.host:
                self.deadline.stop()
                self.login_check.start()
            return
        self.deadline.stop()
        if state == "ready":
            # The QR page and login spinner can share a single document.
            self.login_check.start()
            self.site_label.setText(official_origin(sender.origin) or SITE.rstrip("/"))
            self.browser.show()
            self.footer.setText("已在原会话重试。如果出现新二维码，请重新扫码。" if sender.retried else
                                "扫码确认后如长时间停在「正在打开」，将自动重试一次。离开页面会结束会话。")
            self.retry.setEnabled(True)
            self.stack.setCurrentWidget(self.host)
            self.adjust_browser()
        else:
            self.end_session(state)

    def end_session(self, state="closed"):
        self.login_check.stop()
        self.deadline.stop()
        session, self.session = self.session, None
        self._notice(state)
        if session is not None:
            try:
                session.close()
            except Exception:
                pass

    def open_external(self):
        if QDesktopServices.openUrl(QUrl(SITE)):
            self.end_session()
            self.hint.setText("请在系统浏览器重新扫码，用完后在浏览器中退出微信文件传输助手。")
        else:
            target = self.footer if self.stack.currentWidget() is self.host else self.hint
            target.setText("无法打开系统浏览器，请手动访问 " + SITE)
