"""A native page shared by classic and glass navigation."""
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar,
    QScrollArea, QScroller, QStackedWidget, QVBoxLayout, QWidget,
)

from ..native_transfer import NativeTransferSession, local_ipv4_addresses
from ..transfer import SITE, TransferSession, official_origin, prepare_sdk, sdk_enabled
from .jobs import run_job
from .qr import qr_image
from .widgets import button, horizontal, label, panel


MODE_NATIVE = "native"
MODE_WECHAT = "wechat"


def transfer_mode(value):
    return MODE_WECHAT if str(value or "").strip().lower() == MODE_WECHAT else MODE_NATIVE


def size_text(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


class BrowserHost(QWidget):
    resized = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class FileTransferPage(QWidget):
    scrolls_internally = True
    status_changed = Signal(object, str)

    def __init__(self, settings=None, save_settings=None, receive_root=None, address_provider=None):
        super().__init__()
        self.settings = settings if settings is not None else {}
        self.save_settings = save_settings or (lambda values: True)
        self.receive_root = receive_root
        self.address_provider = address_provider or local_ipv4_addresses
        self.mode = transfer_mode(self.settings.get("transfer_mode"))
        self.session = None
        self.native = None
        self._native_url_shown = None
        self._native_signature = None
        self._last_native_dir = None
        self.setObjectName("Page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAcceptDrops(True)

        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(24, 18, 24, 16)
        self.outer.setSpacing(12)
        header = horizontal(8)
        title = QVBoxLayout()
        title.setSpacing(3)
        title.addWidget(label("文件传输", "heading"))
        title.addWidget(label("在本机和手机之间收发文件。默认使用 EveTech 原生传输，也可切换到微信文件传输助手。", "small"))
        header.addLayout(title, 1)
        self.mode_bar = QFrame()
        self.mode_bar.setObjectName("SegmentBar")
        mode_row = QHBoxLayout(self.mode_bar)
        mode_row.setContentsMargins(5, 4, 5, 4)
        mode_row.setSpacing(3)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.native_mode_button = button("EveTech 原生传输", lambda: self._choose_mode(MODE_NATIVE), "segment")
        self.wechat_mode_button = button("微信文件传输助手", lambda: self._choose_mode(MODE_WECHAT), "segment")
        for item in (self.native_mode_button, self.wechat_mode_button):
            item.setCheckable(True)
            self.mode_group.addButton(item)
            mode_row.addWidget(item)
        header.addWidget(self.mode_bar, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.outer.addLayout(header)

        self.mode_stack = QStackedWidget()
        self.native_panel = self._build_native_panel()
        self.wechat_panel = self._build_wechat_panel()
        self.mode_stack.addWidget(self.native_panel)
        self.mode_stack.addWidget(self.wechat_panel)
        self.outer.addWidget(self.mode_stack, 1)
        self.mode_stack.setCurrentWidget(self._panel_for_mode())
        self._sync_mode_buttons()

        self.open_timer = QTimer(self, interval=0, singleShot=True)
        self.open_timer.timeout.connect(self._open_if_current)
        self.login_check = QTimer(self, interval=1500)
        self.login_check.timeout.connect(self._check_login)
        self.deadline = QTimer(self, interval=20000, singleShot=True)
        self.deadline.timeout.connect(self._timeout)
        self.status_changed.connect(self._result, Qt.ConnectionType.QueuedConnection)
        self.poll_timer = QTimer(self, interval=500)
        self.poll_timer.timeout.connect(self._poll_native)
        self._notice("closed")
        self._reset_native_ui("尚未开始传输。")

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.end_session)
        if self.mode == MODE_WECHAT:
            QTimer.singleShot(1800, self._warm_wechat)

    def _warm_wechat(self):
        # Only prepare local bindings for a saved preference. No page, profile
        # or network session is created. A failed warm-up can retry on open.
        if self.mode == MODE_WECHAT and self.session is None and sdk_enabled():
            run_job(prepare_sdk, lambda _: None, lambda _: None)

    def _panel_for_mode(self):
        return self.native_panel if self.mode == MODE_NATIVE else self.wechat_panel

    def _sync_mode_buttons(self):
        self.native_mode_button.setChecked(self.mode == MODE_NATIVE)
        self.wechat_mode_button.setChecked(self.mode == MODE_WECHAT)

    def _build_native_panel(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        card, content = panel(18, 12)
        top = horizontal(8)
        title_column = QVBoxLayout()
        title_column.setSpacing(3)
        title_column.addWidget(label("EveTech 原生传输", "heading"))
        self.native_message = label("尚未开始。", "small")
        title_column.addWidget(self.native_message)
        top.addLayout(title_column, 1)
        self.native_retry = button("重试", self.start_native, "primary")
        self.native_restart = button("重新开始", self.restart_native, "secondary")
        self.native_stop = button("结束会话", self.stop_native, "secondary")
        for item in (self.native_retry, self.native_restart, self.native_stop):
            top.addWidget(item)
        content.addLayout(top)

        main = horizontal(18)
        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setFixedSize(248, 248)
        self.qr_label.setStyleSheet("background: #ffffff; border-radius: 10px; padding: 10px;")
        main.addWidget(self.qr_label, alignment=Qt.AlignmentFlag.AlignTop)
        detail = QVBoxLayout()
        detail.setSpacing(8)
        self.native_state = label("等待开始", "strong")
        detail.addWidget(self.native_state)
        detail.addWidget(label(
            "同一 Wi-Fi 或热点下，用手机相机或任意扫码软件打开链接；不需要微信。"
            "仅限同一可信局域网使用，离开本页面或隐藏窗口会结束会话。", "muted"))
        url_row = horizontal(6)
        self.native_url = QLineEdit()
        self.native_url.setReadOnly(True)
        self.native_url.setPlaceholderText("启动后显示二维码链接")
        url_row.addWidget(self.native_url, 1)
        self.copy_button = button("复制链接", self.copy_native_url, "secondary")
        url_row.addWidget(self.copy_button)
        detail.addLayout(url_row)
        address_row = horizontal(6)
        address_row.addWidget(label("网络地址", "small"))
        self.address_combo = QComboBox()
        self.address_combo.setAccessibleName("局域网网络地址")
        address_row.addWidget(self.address_combo, 1)
        self.switch_address_button = button("切换地址", self.restart_native, "secondary")
        address_row.addWidget(self.switch_address_button)
        detail.addLayout(address_row)
        self.native_folder = label("", "small")
        detail.addWidget(self.native_folder)
        self.native_feedback = label("", "small")
        detail.addWidget(self.native_feedback)
        main.addLayout(detail, 1)
        content.addLayout(main)

        actions = horizontal(8)
        self.add_files_button = button("添加要发送的文件…", self.choose_files, "primary")
        self.open_folder_button = button("打开接收文件夹", self.open_receive_folder, "secondary")
        actions.addWidget(self.add_files_button)
        actions.addWidget(self.open_folder_button)
        actions.addStretch()
        content.addLayout(actions)
        self.native_files = QListWidget()
        self.native_files.setMinimumHeight(180)
        self.native_files.setAlternatingRowColors(False)
        content.addWidget(self.native_files)
        self.native_download_status = label("", "small")
        self.native_download_status.hide()
        content.addWidget(self.native_download_status)
        self.native_download_progress = QProgressBar()
        self.native_download_progress.setAccessibleName("手机下载进度")
        self.native_download_progress.setTextVisible(False)
        self.native_download_progress.setRange(0, 100)
        self.native_download_progress.hide()
        content.addWidget(self.native_download_progress)
        layout.addWidget(card)
        layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.setWidget(container)
        QScroller.grabGesture(scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        return scroll

    def _build_wechat_panel(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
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
        self.finish = button("结束会话", lambda: self.end_session(), "primary")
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
        return container

    # ---- mode switching and lifecycle ----

    def set_mode(self, mode, persist=True, start=True):
        chosen = transfer_mode(mode)
        if chosen == self.mode:
            self._sync_mode_buttons()
            if start and self._is_currently_open() and self.native is None and self.session is None:
                self._start_current()
            return
        self.end_session()
        self.mode = chosen
        self.mode_stack.setCurrentWidget(self._panel_for_mode())
        self._sync_mode_buttons()
        if persist:
            self.settings["transfer_mode"] = chosen
            try:
                self.save_settings({"transfer_mode": chosen})
            except Exception:
                pass
        if start and self._is_currently_open():
            self._start_current()

    def _choose_mode(self, mode):
        chosen = transfer_mode(mode)
        if chosen == self.mode:
            self._sync_mode_buttons()
            return
        if self.mode == MODE_NATIVE and self.native is not None and self.native.has_active_uploads:
            answer = QMessageBox.question(
                self, "结束当前传输？",
                "手机仍在向电脑发送文件。切换模式会结束本次会话并中断未完成的文件，是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self._sync_mode_buttons()
                return
        self.set_mode(chosen)

    def _is_currently_open(self):
        return self.isVisible() and getattr(self.window(), "current_key", None) == "transfer"

    def _start_current(self):
        if self.mode == MODE_NATIVE:
            self.start_native()
        else:
            self.start_session()

    def showEvent(self, event):
        if self.mode == MODE_WECHAT and self.session is None:
            self._notice("loading")
        super().showEvent(event)
        self.open_timer.start()

    def refresh_on_open(self):
        self.open_timer.start()

    def _open_if_current(self):
        if not self._is_currently_open():
            return
        if self.mode == MODE_NATIVE:
            if self.native is None:
                self.start_native()
        elif self.session is None:
            self.start_session()

    def hideEvent(self, event):
        self.end_session()
        super().hideEvent(event)

    def end_session(self, state="closed"):
        """Stop both backends; safe to call repeatedly from navigation/hide/quit."""
        self.open_timer.stop()
        self._end_wechat(state)
        self.stop_native()

    # ---- native LAN mode ----

    def _reset_native_ui(self, message):
        self.qr_label.clear()
        self.qr_label.hide()
        self.native_url.clear()
        self.native_url.setPlaceholderText("启动后显示二维码链接")
        self.copy_button.setEnabled(False)
        self.native_files.clear()
        self._native_signature = None
        self._native_url_shown = None
        self.native_state.setText("等待开始")
        self.native_message.setText(message)
        self.native_retry.setVisible(True)
        self.native_restart.setVisible(False)
        self.native_stop.setVisible(False)
        self.add_files_button.setEnabled(False)
        self.open_folder_button.setEnabled(bool(self._last_native_dir and Path(self._last_native_dir).is_dir()))
        self.native_folder.setText("")
        self.native_feedback.clear()
        self.native_download_status.hide()
        self.native_download_progress.hide()

    def _native_error(self, title, hint):
        self.qr_label.clear()
        self.qr_label.hide()
        self.native_url.clear()
        self.native_url.setPlaceholderText("启动后显示二维码链接")
        self.copy_button.setEnabled(False)
        self.native_files.clear()
        self._native_signature = None
        self._native_url_shown = None
        self.native_state.setText(title)
        self.native_message.setText(hint)
        self.native_retry.setVisible(True)
        self.native_restart.setVisible(False)
        self.native_stop.setVisible(False)
        self.add_files_button.setEnabled(False)
        self.native_feedback.clear()
        self.native_download_status.hide()
        self.native_download_progress.hide()
        self.poll_timer.stop()

    def _fill_addresses(self, addresses):
        previous = self.address_combo.currentData()
        self.address_combo.clear()
        for name, address in addresses:
            text = address if not name or name == address else f"{name} · {address}"
            self.address_combo.addItem(text, address)
        if previous:
            found = self.address_combo.findData(previous)
            if found >= 0:
                self.address_combo.setCurrentIndex(found)
        self.address_combo.setEnabled(len(addresses) > 1)
        self.switch_address_button.setEnabled(len(addresses) > 1)

    def start_native(self):
        if self.mode != MODE_NATIVE or not self._is_currently_open():
            return
        self.stop_native()
        addresses = list(self.address_provider() or [])
        self._fill_addresses(addresses)
        if not addresses:
            self._native_error("未找到可用的局域网地址",
                               "请先连接 Wi-Fi 或网线，然后点击「重试」。宿舍/校园网络若启用设备隔离，手机可能无法访问。")
            return
        address = self.address_combo.currentData() or addresses[0][1]
        session = None
        try:
            session = NativeTransferSession(bind_address=address, receive_root=self.receive_root)
            session.start()
        except Exception:
            if session is not None:
                try:
                    session.stop()
                except Exception:
                    pass
            self._native_error("无法启动传输服务",
                               "请检查该网络地址是否仍可用，以及 Windows 防火墙是否允许 EveTech 的专用网络访问，然后重试。")
            return
        self.native = session
        self._last_native_dir = str(session.incoming_dir)
        self._native_signature = None
        self._native_url_shown = None
        self.native_retry.setVisible(False)
        self.native_restart.setVisible(True)
        self.native_stop.setVisible(True)
        self.add_files_button.setEnabled(True)
        self.open_folder_button.setEnabled(True)
        self.poll_timer.start()
        self._render_native()

    def restart_native(self):
        if self.native is not None and self.native.has_active_uploads:
            answer = QMessageBox.question(
                self, "重新开始传输？",
                "手机仍在向电脑发送文件。重新开始会中断未完成的文件并生成新的二维码，是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.stop_native()
        self.start_native()

    def stop_native(self):
        self.poll_timer.stop()
        session, self.native = self.native, None
        if session is not None:
            self._last_native_dir = str(session.incoming_dir)
            try:
                session.stop()
            except Exception:
                pass
        if self.mode == MODE_NATIVE:
            self._reset_native_ui("本次会话已结束。点击「重试」生成新的二维码。")
        else:
            self.qr_label.hide()
            self.native_url.clear()
            self.add_files_button.setEnabled(False)
            self.native_files.clear()
            self._native_signature = None

    def _poll_native(self):
        if self.native is None:
            self.poll_timer.stop()
            return
        snap = self.native.snapshot()
        if snap.get("expired"):
            self.stop_native()
            self._native_error("本次会话已过期",
                               "为保护文件，传输服务已自动停止。点击「重试」可生成新的二维码。")
            return
        self._render_native(snap)

    def _render_native(self, snap=None):
        if self.native is None:
            return
        if snap is None:
            snap = self.native.snapshot()
        paired = bool(snap.get("paired"))
        if not paired:
            pair_url = snap.get("pair_url") or ""
            if pair_url and self._native_url_shown != pair_url:
                self._native_url_shown = pair_url
                self.native_url.setText(pair_url)
                pixmap = QPixmap.fromImage(qr_image(pair_url)).scaled(
                    224, 224, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
                self.qr_label.setPixmap(pixmap)
                self.qr_label.show()
                self.copy_button.setEnabled(True)
            self.native_state.setText("等待手机扫码")
            self.native_message.setText("用手机相机或任意扫码软件扫描二维码，在浏览器中打开即可。")
        else:
            self._native_url_shown = None
            self.qr_label.hide()
            self.native_url.clear()
            self.native_url.setPlaceholderText("已连接设备，无需重复扫码")
            self.copy_button.setEnabled(False)
            address = snap.get("paired_address") or ""
            self.native_state.setText(f"已连接设备：{address}" if address else "已连接设备")
            active = snap.get("active_uploads") or []
            if active:
                self.native_message.setText("正在接收文件，请保持电脑上的传输页面打开。")
            else:
                self.native_message.setText("已连接手机浏览器；如需更换手机，请点击「重新开始」生成新二维码。")
        incoming_dir = snap.get("incoming_dir") or ""
        self.native_folder.setText(f"接收文件夹：{incoming_dir}" if incoming_dir else "")
        entries = []
        for record in snap.get("outgoing") or []:
            entries.append(("out", record["id"], f"发送 →  {record['name']}  ·  {size_text(record['size'])}", record["name"]))
        for record in snap.get("active_uploads") or []:
            entries.append(("active", record["id"],
                            f"接收中 ←  {record['name']}  ·  {size_text(record['received'])} / {size_text(record['length'])}",
                            record["name"]))
        for record in snap.get("incoming") or []:
            entries.append(("in", record["id"], f"已接收 ←  {record['name']}  ·  {size_text(record['size'])}", record["name"]))
        signature = tuple((kind, file_id, text) for kind, file_id, text, _name in entries)
        if signature != self._native_signature:
            self._native_signature = signature
            self.native_files.clear()
            if not entries:
                item = QListWidgetItem("还没有共享或接收文件。点击「添加要发送的文件…」选择电脑上的文件。")
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.native_files.addItem(item)
            else:
                for _kind, _file_id, text, name in entries:
                    item = QListWidgetItem(text)
                    item.setToolTip(name)
                    self.native_files.addItem(item)
        self._render_native_downloads(snap)

    def _render_native_downloads(self, snap):
        active = snap.get("active_downloads") or []
        if not active:
            self.native_download_status.hide()
            self.native_download_progress.hide()
            return
        total = sum(max(0, int(item.get("size") or 0)) for item in active)
        sent = sum(max(0, int(item.get("sent") or 0)) for item in active)
        percent = min(100, sent * 100 // total) if total else 0
        if len(active) == 1:
            item = active[0]
            title = f"手机正在下载：{item.get('name', '文件')} · {size_text(sent)} / {size_text(total)}"
        else:
            title = f"手机正在下载 {len(active)} 个文件 · {size_text(sent)} / {size_text(total)}"
        self.native_download_status.setText(f"{title} · {percent}%")
        self.native_download_progress.setRange(0, 100)
        self.native_download_progress.setValue(percent)
        self.native_download_status.show()
        self.native_download_progress.show()

    def copy_native_url(self):
        if self.native is not None and self.native.pair_url:
            QApplication.clipboard().setText(self.native.pair_url)
            self.native_feedback.setText("二维码链接已复制。请只在可信设备上粘贴打开。")

    def choose_files(self):
        if self.native is None:
            return
        files, _filter = QFileDialog.getOpenFileNames(self, "选择要发送到手机的文件")
        self._add_native_files(files)

    def _add_native_files(self, paths):
        if self.native is None:
            return
        added = 0
        for path in paths:
            try:
                self.native.add_file(path)
                added += 1
            except Exception:
                continue
        if added:
            self.native_feedback.setText(f"已添加 {added} 个共享文件；手机端点击「刷新列表」后可下载。")
            self._render_native()

    def open_receive_folder(self):
        folder = None
        if self.native is not None:
            folder = self.native.incoming_dir
        elif self._last_native_dir:
            folder = Path(self._last_native_dir)
        if folder is None or not Path(folder).is_dir():
            self.native_feedback.setText("接收文件夹尚未创建，请先开始传输。")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self.native_feedback.setText("无法打开文件夹，请手动访问显示的接收路径。")

    def dragEnterEvent(self, event):
        if self.mode == MODE_NATIVE and self.native is not None and event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        if self.mode == MODE_NATIVE and self.native is not None and event.mimeData().hasUrls():
            paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
            self._add_native_files(paths)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    # ---- existing WeChat mode ----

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

    def start_session(self):
        if self.mode != MODE_WECHAT or not self.isVisible() or getattr(self.window(), "current_key", None) != "transfer":
            return
        self.open_timer.stop()
        self._end_wechat("loading")
        try:
            # A hidden stacked widget still has its default size. Size the HWND
            # before the controller paints its first frame, including on HiDPI.
            self.host.setGeometry(self.stack.contentsRect())
            self.session = TransferSession(int(self.host.winId()), self.status_changed.emit)
            self.finish.setEnabled(True)
            self.deadline.start()
            self.adjust_browser()
            self.session.start()
        except Exception:
            self._end_wechat("runtime")

    def adjust_browser(self):
        if self.session is not None:
            scale = self.host.devicePixelRatioF()
            try:
                self.session.resize(max(1, round(self.host.width() * scale)),
                                    max(1, round(self.host.height() * scale)))
            except Exception:
                self._end_wechat("runtime")

    def _check_login(self):
        if self.session is not None and self.stack.currentWidget() is self.host:
            self.session.check_login()

    def _timeout(self):
        if self.stack.currentWidget() is self.host:
            # A slow navigation may still succeed. Never interrupt a download.
            self.footer.setText("微信响应较慢。可以继续等待，或点击「改用浏览器」重新扫码。")
        elif self.session is not None:
            self._end_wechat("network")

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
            self._end_wechat("login")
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
            self._end_wechat(state)

    def _end_wechat(self, state="closed"):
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
            self._end_wechat()
            self.hint.setText("请在系统浏览器重新扫码，用完后在浏览器中退出微信文件传输助手。")
        else:
            target = self.footer if self.stack.currentWidget() is self.host else self.hint
            target.setText("无法打开系统浏览器，请手动访问 " + SITE)
