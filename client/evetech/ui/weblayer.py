"""Host the bundled glass UI in the system WebView2 runtime.

The packaged app no longer ships Chromium. Instead the glass layer renders inside
Microsoft Edge WebView2, which Windows 10/11 provides as a system component. The
module talks to the page through pywv2's Promise bridge: every command returns a
JSON value, and state is pushed back with a dispatched event.
"""

import json
import os
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from .. import VERSION

try:
    from pywv2 import WebView
except Exception:  # pragma: no cover - optional dependency
    WebView = None

# Commands the page may call. Keep this list closed: anything else is refused.
COMMANDS = {
    "ready": (),
    "openSection": (str,),
    "setMonitoring": (bool,),
    "openExamples": (),
    "checkUpdates": (),
    "applyAppearance": (str, str, int, int),
    "saveMonitoring": (int, bool, bool),
    "saveMonitor": (int, bool, bool, str, bool, int),
    "saveKeyboard": (bool,),
    "saveMemory": (bool,),
    "saveUpdates": (bool,),
    "saveBing": (bool,),
    "saveAI": (str, str, str, str, str, str),
    "saveGoose": (bool, bool, bool, bool, bool, dict, bool),
    "refreshModels": (str,),
    "navigate": (str,),
    "capture": (),
    "interact": (str, str, str, str),
    "action": (str,),
    "painted": (str,),
    "prepareSweep": (),
}


def webview2_available():
    if os.environ.get("EVETECH_DISABLE_WEBVIEW2") == "1":
        return False
    return WebView is not None


def profile_dir():
    """Writable WebView2 profile directory (override via EVETECH_WEBVIEW_PROFILE)."""
    candidates = []
    override = os.environ.get("EVETECH_WEBVIEW_PROFILE")
    if override:
        candidates.append(Path(override))
    data = os.environ.get("EVETECH_DATA_DIR")
    if data:
        candidates.append(Path(data) / "webview2")
    base = os.environ.get("LOCALAPPDATA")
    if base:
        candidates.append(Path(base) / "EveTech" / "webview2")
    candidates.append(Path(os.environ.get("TEMP", str(Path.home()))) / "EveTech-webview2")
    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            return path
        except OSError:
            continue
    raise OSError("没有可写的 WebView2 配置目录")


def _coerce(expected, value):
    if expected is bool:
        if isinstance(value, bool):
            return value
        raise TypeError("expected bool")
    if expected is int:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("expected int")
        return int(value)
    if expected is str:
        if not isinstance(value, str) or len(value) > 4096:
            raise TypeError("expected str")
        return value
    if expected is dict:
        if not isinstance(value, dict) or len(value) > 64:
            raise TypeError("expected mapping")
        return value
    raise TypeError("unsupported")


class JsApi:
    """The only object exposed to the page: call(name, json_args)."""

    def __init__(self, bridge):
        self.bridge = bridge

    def invoke(self, name, payload):
        if not isinstance(name, str) or name not in COMMANDS:
            return {"error": "unknown"}
        try:
            args = json.loads(payload or "[]")
            if not isinstance(args, list) or len(args) != len(COMMANDS[name]):
                return {"error": "arguments"}
            values = [_coerce(kind, value) for kind, value in zip(COMMANDS[name], args)]
            if name == "ready":
                # Publishing is already deferred, so this call only toggles state
                # and can run inline; a queued timer never fires inside a WebView2
                # message callback.
                self.bridge.ready()
                return {"ok": True}
            result = getattr(self.bridge, name)(*values)
        except Exception:
            return {"error": "failed"}
        return {"ok": result}


class WebLayer(QWidget):
    """A Qt widget whose native child hosts the WebView2 controller."""

    renderProcessTerminated = Signal(int, int)

    def __init__(self, parent, bridge_factory):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors, True)
        self.setAutoFillBackground(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._view = None
        self.bridge = bridge_factory(self)
        self._closed = False

    # ---------------------------------------------------------------- lifecycle
    def start(self, html_path: Path):
        if WebView is None:
            return False
        try:
            self._view = WebView(
                "EveTech", size=(max(self.width(), 800), max(self.height(), 600)),
                parent_hwnd=int(self.winId()), user_data_dir=str(profile_dir()),
            ).start()
            width, height = self._pixels()
            self._view.set_bounds(0, 0, width, height)
            self._view.on("process_failed", lambda payload, user: self.renderProcessTerminated.emit(1, 0))
            self._view.on("web_message_received", self._on_message)
            # WebView2 keeps a disk cache per URL; a version suffix makes every
            # release load the freshly bundled document instead of a stale copy.
            self._view.navigate(Path(html_path).resolve().as_uri() + f"?v={VERSION}")
            self._view.wait_loaded(8000)
            # The document boots once the pywv2 shim announces itself; nudge it in
            # case the announcement raced with the bundled module script.
            for delay in (0, 400, 1500):
                QTimer.singleShot(delay, self._announce_bridge)
            if os.environ.get("EVETECH_WEBVIEW_DUMP"):
                for delay in (800, 2500, 5000):
                    QTimer.singleShot(delay, self._dump_diagnostics)
            # WebView2 delivers JS calls and events through its own message pump;
            # Qt owns the loop here, so service it from a short timer.
            self._pump = QTimer(self, interval=10)
            self._pump.timeout.connect(self._service)
            self._pump.start()
        except Exception:
            self._log_failure()
            self._view = None
            return False
        return True

    def _log_failure(self):
        if os.environ.get("EVETECH_WEBVIEW_DEBUG") == "1":
            traceback.print_exc()
        try:
            with open(profile_dir() / "layer.log", "a", encoding="utf-8") as handle:
                handle.write(traceback.format_exc() + "\n")
        except Exception:
            pass

    # ------------------------------------------------------------- js commands
    def _on_message(self, payload, user=None):
        """The page sends {id, name, args} through chrome.webview.postMessage."""
        try:
            raw = payload.get("message") if isinstance(payload, dict) else payload
            message = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(raw, str) and isinstance(message, str):
                message = json.loads(message)
            if not isinstance(message, dict) or "name" not in message:
                return
            # A first-use key binding can open a native modal dialog. Return from
            # WebView2's message callback before entering a nested Qt event loop.
            if message["name"] == "saveAI":
                QTimer.singleShot(0, self, lambda: self._dispatch(message))
                return
            self._dispatch(message)
        except Exception:
            return

    def _dispatch(self, message):
        try:
            result = JsApi(self.bridge).invoke(message.get("name"), json.dumps(message.get("args", [])))
            if "id" in message:
                self.push_event("result", {"id": message["id"], "ok": result.get("ok")})
        except Exception:
            return

    def push_event(self, name, payload):
        if self._view is not None:
            try:
                self._view.js.dispatch(name, payload)
            except Exception:
                pass

    def _service(self):
        if self._view is not None:
            try:
                self._view.pump(2)
            except Exception:
                pass

    def stop(self):
        timer = getattr(self, "_pump", None)
        if timer is not None:
            timer.stop()
            self._pump = None
        if self._view is not None:
            try:
                self._view.close()
            except Exception:
                pass
            self._view = None

    # -------------------------------------------------------------- compatibility
    def page(self):
        """Older call sites expect a page object; the layer is the page now."""
        return self

    def runJavaScript(self, script):
        if self._view is not None:
            try:
                self._view.exec_script(script)
            except Exception:
                pass

    def setBackgroundColor(self, color):
        if isinstance(color, QColor):
            self.setStyleSheet(f"background:{color.name()};")

    def focusProxy(self):
        return self if self._view is not None else None

    # --------------------------------------------------------------- state push
    def push_state(self, state):
        if self._view is not None:
            try:
                self._view.js.dispatch("state", state)
            except Exception:
                pass

    # ------------------------------------------------------------------ geometry
    def _dump_diagnostics(self):
        target = os.environ.get("EVETECH_WEBVIEW_DUMP")
        if not target or self._view is None:
            return
        try:
            info = self._view.eval(
                "JSON.stringify({webgl2:!!document.createElement('canvas').getContext('webgl2'),"
                "title:document.title,"
                "cls:document.querySelector('.workbench')?.className||'',"
                "hosts:document.querySelectorAll('[data-glass-host]').length})")
            with open(target, "a", encoding="utf-8") as handle:
                handle.write(str(info) + "\n")
        except Exception:
            pass

    def _announce_bridge(self):
        if self._view is not None:
            try:
                self._view.exec_script("window.dispatchEvent(new Event('pywv2ready'))")
            except Exception:
                pass

    def _pixels(self):
        """WebView2 bounds are physical pixels; Qt widget sizes are logical."""
        ratio = self.devicePixelRatioF() or 1.0
        return max(1, round(self.width() * ratio)), max(1, round(self.height() * ratio))

    def _sync_bounds(self):
        if self._view is not None:
            try:
                width, height = self._pixels()
                self._view.set_bounds(0, 0, width, height)
            except Exception:
                pass

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_bounds()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_bounds()

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)
