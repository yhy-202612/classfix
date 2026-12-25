"""A standalone, private WebView2 controller for the official WeChat site.

The local glass UI owns pywv2's single controller and its privileged command
channel. The transfer view has no host objects or message bridge. Its read-only
login check returns only a state code, never page text or credentials.
"""
import ctypes
import json
import os
from functools import cache
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from .update import install_root

# The QR entry and the signed-in page can be on different WeChat hosts.
# Keep exact origins: neither arbitrary qq.com pages nor other ports belong here.
OFFICIAL_ORIGINS = ("https://filehelper.weixin.qq.com", "https://szfilehelper.weixin.qq.com")
SITE = OFFICIAL_ORIGINS[0] + "/"


# A WeChat login can change in place without NavigationStarting/Completed.
# Inspect only the visible central card, never return its contents to the host.
# Stop checking when a message editor appears, even if it contains similar text.
LOGIN_CHECK = r"""
(() => {
    if (!__ORIGINS__.includes(location.origin)) return 0;
    const visible = el => {
        const style = getComputedStyle(el);
        return el.getClientRects().length && style.visibility === "visible" && style.opacity !== "0";
    };
    for (const el of document.querySelectorAll('textarea,[contenteditable]:not([contenteditable="false"]),[role="textbox"]')) {
        if (visible(el)) return 2;
    }
    for (let el = document.elementFromPoint(innerWidth / 2, innerHeight / 2); el; el = el.parentElement) {
        if (el === document.body || el === document.documentElement) break;
        const rect = el.getBoundingClientRect();
        if (rect.width > 580 || rect.height > 640 || !visible(el)) continue;
        const label = (el.innerText || "").replace(/\s/g, "");
        if (/^正在(?:打开|加载)[.…。·]*取消$/.test(label)) return 1;
    }
    return 0;
})()
""".replace("__ORIGINS__", json.dumps(OFFICIAL_ORIGINS))
LOGIN_TIMEOUT = 15


def official_origin(url):
    try:
        parts = urlsplit(url)
        origin = "https://" + parts.netloc.lower().removesuffix(":443")
        if parts.scheme == "https" and origin in OFFICIAL_ORIGINS:
            return origin
    except (ValueError, TypeError, AttributeError):
        pass
    return None


def official_url(url):
    return official_origin(url) is not None


_sdk_lock = Lock()


@cache
def load_sdk():
    import comtypes.client as client
    import comtypes.stream  # Imported by the generated type library in frozen builds.

    directory = install_root() / "tools" / "transfer"
    # Don't write executable Python wrappers into a shared classroom profile.
    previous = client.gen_dir
    try:
        client.gen_dir = None
        sdk = client.GetModule(str(directory / "WebView2.tlb"))
    finally:
        client.gen_dir = previous
    loader = ctypes.WinDLL(str(directory / "WebView2Loader.dll"))
    create = loader.CreateCoreWebView2EnvironmentWithOptions
    create.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p,
                       ctypes.POINTER(sdk.ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler))
    create.restype = ctypes.HRESULT
    return sdk, loader


def prepare_sdk():
    # The first GetModule generates Python bindings for the entire type library.
    # Serialize cold loads (including a quick close/reopen) on worker threads.
    # Only the bindings and DLL are shared, never a COM object or user profile.
    import comtypes

    comtypes.CoInitialize()
    try:
        with _sdk_lock:
            return load_sdk()
    finally:
        comtypes.CoUninitialize()


def sdk_enabled():
    return os.name == "nt" and os.environ.get("EVETECH_DISABLE_WEBVIEW2") != "1"


class TransferSession:
    def __init__(self, hwnd, report):
        self.hwnd = hwnd
        self.report = report
        self.closed = False
        self.controller = self.web = None
        self.bounds = (1, 1)
        self.origin = OFFICIAL_ORIGINS[0]
        self.navigation_id = None
        self.retried = False
        self._watch_login = True
        self._reset_probe()

    def _reset_probe(self):
        self._pending = None
        self._opening_since = None
        self._last_sample = None

    def check_login(self):
        if self.closed or not self._watch_login or self._pending is not None or self.web is None:
            return
        token = self._pending = object()

        def checked(error, value):
            if self.closed or self._pending is not token:
                return
            self._pending = None
            if not error and value == "2":
                self._watch_login = False
                self.report(self, "editor")
            if error or value != "1":
                self._reset_probe()
                return

            now = monotonic()
            # Never count time asleep or waiting for a hung renderer as evidence.
            if self._last_sample is None or now - self._last_sample > 4:
                self._opening_since = now
            self._last_sample = now
            if now - self._opening_since >= LOGIN_TIMEOUT:
                self._watch_login = False
                self.report(self, "stalled")

        try:
            if not official_url(self.web.Source):
                self._reset_probe()
                return
            self.web.ExecuteScript(LOGIN_CHECK, self._handler("ExecuteScriptCompletedHandler", checked))
        except Exception:
            # Failure of an optional check must not close a working transfer.
            self._reset_probe()

    def recover_login(self):
        # Called by Qt outside the COM callback. A newer navigation invalidates
        # the queued stall signal. Never replay a login URL or a POST request.
        if self.closed or self.web is None or self._opening_since is None or self._watch_login:
            return
        self._reset_probe()
        if self.retried:
            self.report(self, "retry_failed")
            return
        self.retried = True
        try:
            self.web.Navigate(self.origin + "/")
        except Exception:
            self.report(self, "retry_failed")

    def start(self):
        if not sdk_enabled():
            raise OSError("WebView2 unavailable")
        from .ui.jobs import run_job
        run_job(prepare_sdk, self._sdk_ready, self._sdk_failed)

    def _sdk_failed(self, _error):
        if not self.closed:
            self.report(self, "runtime")

    def _sdk_ready(self, bindings):
        # run_job delivers on the Qt thread, which owns the HWND and WebView2.
        if self.closed:
            return
        try:
            self.sdk, self.loader = bindings
            root = Path(os.environ["LOCALAPPDATA"]) / "EveTech" / "TransferWebView2"
            callback = self._handler("CreateCoreWebView2EnvironmentCompletedHandler", self._environment)
            self.loader.CreateCoreWebView2EnvironmentWithOptions(None, str(root), None, callback)
        except Exception:
            self._sdk_failed(None)

    def _handler(self, name, fn):
        from comtypes import COMObject

        class Callback(COMObject):
            _com_interfaces_ = [getattr(self.sdk, "ICoreWebView2" + name)]

            def Invoke(handler, sender, args):
                try:
                    fn(sender, args)
                except Exception:
                    if not self.closed:
                        self.report(self, "runtime")

        return Callback()

    def _environment(self, error, environment):
        if self.closed:
            return
        if error or not environment:
            self.report(self, "runtime")
            return
        env = environment.QueryInterface(self.sdk.ICoreWebView2Environment10)
        options = env.CreateCoreWebView2ControllerOptions()
        options.ProfileName = "Transfer-" + uuid4().hex
        options.IsInPrivateModeEnabled = True
        env.CreateCoreWebView2ControllerWithOptions(
            self.hwnd, options, self._handler("CreateCoreWebView2ControllerCompletedHandler", self._created))

    def _created(self, error, controller):
        if self.closed:
            if controller:
                controller.Close()
            return
        if error or not controller:
            self.report(self, "runtime")
            return
        self.controller = controller.QueryInterface(self.sdk.ICoreWebView2Controller)
        web = self.web = self.controller.CoreWebView2
        if not web.QueryInterface(self.sdk.ICoreWebView2_13).Profile.IsInPrivateModeEnabled:
            self.report(self, "runtime")
            return
        settings = web.Settings
        settings.IsWebMessageEnabled = False
        settings.AreHostObjectsAllowed = False
        settings.AreDevToolsEnabled = False
        settings.IsBuiltInErrorPageEnabled = False
        settings.AreDefaultContextMenusEnabled = False
        settings.IsStatusBarEnabled = False
        for event, handler in (
            ("NavigationStarting", self._starting),
            ("NavigationCompleted", self._completed),
            ("NewWindowRequested", self._popup),
            ("PermissionRequested", self._permission),
            ("ProcessFailed", self._failed),
        ):
            getattr(web, "add_" + event)(self._handler(event + "EventHandler", handler))
        self.resize(*self.bounds)
        self.controller.IsVisible = True
        web.Navigate(SITE)

    def _starting(self, sender, args):
        args.Cancel = self.closed or not official_url(args.uri)
        if not args.Cancel and self.navigation_id != args.NavigationId:
            self._reset_probe()
            self.navigation_id = args.NavigationId
            self.report(self, "navigating")

    def _popup(self, sender, args):
        args.Handled = True
        if not self.closed and args.IsUserInitiated and official_url(args.uri):
            self.web.Navigate(args.uri)

    def _permission(self, sender, args):
        args.State = self.sdk.COREWEBVIEW2_PERMISSION_STATE_DENY

    def _completed(self, sender, args):
        if self.closed:
            return
        if self.navigation_id is not None and args.NavigationId != self.navigation_id:
            return  # A newer navigation already owns the loading indicator.
        # A download can cancel a top-level navigation without replacing the page.
        if not args.IsSuccess and args.WebErrorStatus == self.sdk.COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED:
            self.report(self, "cancelled")
            return
        origin = official_origin(sender.Source) if args.IsSuccess else None
        ok = (origin is not None
              and args.QueryInterface(self.sdk.ICoreWebView2NavigationCompletedEventArgs2).HttpStatusCode < 400)
        if ok:
            self.origin = origin
            self._reset_probe()
            self._watch_login = True
        self.report(self, "ready" if ok else "network")

    def _failed(self, sender, args):
        if not self.closed:
            self.report(self, "runtime")

    def resize(self, width, height):
        self.bounds = (width, height)
        if self.controller is not None:
            self.controller.Bounds = self.sdk.tagRECT(0, 0, width, height)
            self.controller.NotifyParentWindowPositionChanged()

    def close(self):
        self.closed = True
        self._reset_probe()
        controller, self.controller, self.web = self.controller, None, None
        if controller is not None:
            controller.Close()
