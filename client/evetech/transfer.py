"""A standalone, private WebView2 controller for the official WeChat site.

The local glass UI owns pywv2's single controller and its privileged command
channel. The transfer view has no host objects, message bridge or page scripts.
"""
import ctypes
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .update import install_root

SITE = "https://filehelper.weixin.qq.com/"


def official_url(url):
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc.lower() in (
            "filehelper.weixin.qq.com", "filehelper.weixin.qq.com:443")
    except (ValueError, TypeError, AttributeError):
        return False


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


class TransferSession:
    def __init__(self, hwnd, report):
        self.hwnd = hwnd
        self.report = report
        self.closed = False
        self.controller = self.web = None
        self.bounds = (1, 1)
        self.navigation_id = None

    def start(self):
        if os.name != "nt" or os.environ.get("EVETECH_DISABLE_WEBVIEW2") == "1":
            raise OSError("WebView2 unavailable")
        self.sdk, self.loader = load_sdk()
        root = Path(os.environ["LOCALAPPDATA"]) / "EveTech" / "TransferWebView2"
        callback = self._handler("CreateCoreWebView2EnvironmentCompletedHandler", self._environment)
        self.loader.CreateCoreWebView2EnvironmentWithOptions(None, str(root), None, callback)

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
        ok = (args.IsSuccess and official_url(sender.Source)
              and args.QueryInterface(self.sdk.ICoreWebView2NavigationCompletedEventArgs2).HttpStatusCode < 400)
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
        controller, self.controller, self.web = self.controller, None, None
        if controller is not None:
            controller.Close()
