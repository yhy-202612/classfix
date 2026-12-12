"""Connect the upstream Liquid Glass controls to local settings."""

import json

from PySide6.QtCore import QEvent, QFile, QTimer, QIODevice, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from .. import VERSION, wallpaper
from ..desktop_goose import GOOSE_MOTION
from ..goose_install import GOOSE_PAGE
from .theme import THEMES
from .workspace import Workspace

try:
    from PySide6.QtWebChannel import QWebChannel
    from PySide6.QtWebEngineCore import QWebEngineScript, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None


class SettingsBridge(QObject):
    available = Signal()
    section_requested = Signal(str)
    monitoring_changed = Signal(bool)
    examples_requested = Signal()
    update_requested = Signal()

    def __init__(self, parent, page):
        super().__init__(parent)
        self.page = page

    @Slot()
    def ready(self):
        self.last_payload = None
        self.available.emit()

    @Slot(str)
    def openSection(self, section):
        self.section_requested.emit(section)

    @Slot(bool)
    def setMonitoring(self, enabled):
        self.monitoring_changed.emit(enabled)

    @Slot()
    def openExamples(self):
        self.examples_requested.emit()

    @Slot()
    def checkUpdates(self):
        self.update_requested.emit()

    @Slot(str, str, int, int, result=bool)
    def applyAppearance(self, theme, material, x, y):
        return self.page.apply_web_appearance(theme, material, x, y)

    @Slot(int, bool, bool, result=bool)
    def saveMonitoring(self, threshold, etw, memory):
        return self.page.save_web_monitoring(threshold, etw, memory)

    def watch(self):
        """Only publish allowlisted values. Never echo API secrets into the document."""
        if hasattr(self, "changed"):
            return
        p = self.page
        self.goose = g = p.window().pages["goose"][0]
        self.wall = w = p.window().pages["wallpaper"][0]
        self.changed = QTimer(self, interval=16, singleShot=True)
        self.changed.timeout.connect(self.publish)
        self.workspace = Workspace(p.window(), self.schedule)
        self.last_payload = None
        for item in (p.event_log_status, p.update_status, p.ai_status, p.ollama_status, p.detected,
                     g.goose_status, g.goose_availability, g.goose_motion_status, w.wallpaper_status):
            item.textChanged.connect(self.schedule)
        for item in (g.goose_enabled, g.goose_debug, g.goose_weekends, g.goose_stock_stop,
                     g.touch_keyboard, w.bing_at_login, p.monitor):
            item.toggled.connect(self.schedule)
        for item in (g.goose_controls, g.goose_choose, w.aurora_apply, p.ollama_refresh,
                     p.update_button, p.local_button):
            item.installEventFilter(self)
        for item in (g.goose_progress, *(c for c, scale in g.goose_motion.values())):
            item.valueChanged.connect(self.schedule)
        g.goose_folder.textChanged.connect(self.schedule)
        p.path.textChanged.connect(self.schedule)
        # The native module's own availability timer only runs when it is on screen.
        self.rescan = QTimer(self, interval=2000)
        self.rescan.timeout.connect(g.refresh_goose_availability)
        self.parent().installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.EnabledChange:
            self.schedule()
        elif watched is self.parent():
            if event.type() == QEvent.Type.Hide:
                self.rescan.stop()
            elif event.type() == QEvent.Type.Show:
                self.schedule()
        return super().eventFilter(watched, event)

    @Slot()
    def schedule(self, *_):
        if not self.changed.isActive():
            self.changed.start()

    @Slot()
    def publish(self):
        p = self.page
        if not p.using_web():
            return
        g, w = self.goose, self.wall
        if p.active_section == "goose" and p.window().current_key == "settings" and self.parent().isVisible():
            if not self.rescan.isActive():
                self.rescan.start()
                g.refresh_goose_availability()
        else:
            self.rescan.stop()
        combo = p.ollama_model
        color = p.app.palette().window().color()
        theme = p.values.get("theme", "light")
        payload = json.dumps({
            "workspace": self.workspace.snapshot(),
            "section": p.active_section, "location": p.location, "version": VERSION,
            "theme": p.theme.currentData(), "material": p.material.currentData(),
            "themes": [{"value": key, "label": name, "colors": colors}
                       for key, (name, colors) in THEMES.items()],
            "palette": THEMES.get(theme, THEMES["light"])[1],
            "background": color.name(), "dark": color.lightness() < 128,
            "monitor": p.monitor.isChecked(), "etw": p.media_etw.isChecked(),
            "memory": p.memory_alerts.isChecked(), "threshold": p.threshold.value(),
            "startup": p.startup.isChecked(), "path": p.path.text(),
            "eventLog": p.event_log_status.text(), "detected": p.detected.text(),
            "provider": p.ai_provider.currentData(), "url": p.url.text(), "model": p.model.text(),
            "ollama": p.ollama_url.text(), "ollamaModel": combo.currentData() or "",
            "models": [{"value": combo.itemData(i), "label": combo.itemText(i)}
                       for i in range(combo.count())],
            "aiStatus": p.ai_status.text(), "localStatus": p.ollama_status.text(),
            "readingModels": not p.ollama_refresh.isEnabled(),
            "auto": p.auto_check.isChecked(), "updateLabel": p.update_current.text(),
            "updateStatus": p.update_status.text(), "updateAction": p.update_button.text(),
            "updating": not p.update_button.isEnabled(),
            "goose": g.goose_enabled.isChecked(), "weekends": g.goose_weekends.isChecked(),
            "debug": g.goose_debug.isChecked(), "keyboard": g.touch_keyboard.isChecked(),
            "stock": g.goose_stock_stop.isChecked(), "folder": g.goose_folder.text(),
            "motion": {key: {"value": control.value(), "min": GOOSE_MOTION[key][2] / scale,
                             "max": control.maximum(), "step": control.singleStep(),
                             "title": control.accessibleName(), "suffix": control.suffix()}
                       for key, (control, scale) in g.goose_motion.items()},
            "gooseStatus": g.goose_status.text(), "availability": g.goose_availability.text(),
            "motionStatus": g.goose_motion_status.text(), "installed": g.goose_controls.isEnabled(),
            "canInstall": g.goose_choose.isEnabled(), "installing": g.goose_busy,
            "progress": g.goose_progress.value(), "total": g.goose_progress.maximum(),
            "wallpaperStatus": w.wallpaper_status.text(), "bing": w.bing_at_login.isChecked(),
            "wallpaperBusy": not w.aurora_apply.isEnabled(),
        })
        # The isolated, bundled document subscribes before ready(). JSON is the only
        # expression inserted, including user-entered paths and provider labels.
        if payload != self.last_payload:
            self.last_payload = payload
            self.parent().page().runJavaScript("window.renderSettings?.(" + payload + ")")

    @Slot(str)
    def navigate(self, route):
        window = self.page.window()
        if self.page.using_web() and route in window.pages:
            window.navigate(route)
            self.publish()

    @Slot()
    def capture(self):
        button = self.page.window().capture_button
        if self.page.using_web() and button is not None and button.isEnabled():
            QTimer.singleShot(0, button.click)

    @Slot(str, str, str, str, result=bool)
    def interact(self, route, key, verb, value):
        return self.page.using_web() and self.workspace.perform(route, key, verb, value)

    @Slot(str)
    def painted(self, theme):
        transition = self.page.theme_transition
        if transition is not None and theme == self.page.values.get("theme"):
            transition.painted()

    @Slot()
    def prepareSweep(self):
        self.page.warm_sweep()

    @Slot(str, result=bool)
    def action(self, name):
        p, g, w = self.page, self.goose, self.wall
        # Bind only existing UI actions. Disabled controls must stay disabled in both views.
        controls = {"check": p.update_button, "local": p.local_button, "choose": g.goose_choose,
                    "download": g.goose_download, "import": g.goose_import, "preview": g.goose_preview,
                    "aurora": w.aurora_apply, "lively": w.lively_open, "bing": w.bing_open}
        commands = {"ffprobe": p.choose, "export": w.export_aurora, "spotlight": w.open_background_settings}
        sites = {"gooseSite": GOOSE_PAGE, "livelySite": wallpaper.LIVELY_SITE, "bingSite": wallpaper.BING_SITE}
        if name in controls and controls[name].isEnabled():
            controls[name].click()
        elif name in commands:
            if commands[name]() is False:
                return False
        elif name in sites:
            return QDesktopServices.openUrl(QUrl(sites[name]))
        else:
            return False
        self.publish()
        return True

    @Slot(int, bool, bool, str, bool, result=bool)
    def saveMonitor(self, threshold, etw, memory, path, startup):
        return self.page.save_web_monitoring(threshold, etw, memory, path, startup)

    @Slot(bool, result=bool)
    def saveUpdates(self, enabled):
        values = {"update_check": "1" if enabled else "0"}
        if not self.page.save_values(values):
            return False
        self.page.values.update(values)
        self.page.auto_check.setChecked(enabled)
        self.publish()
        return True

    @Slot(bool, result=bool)
    def saveBing(self, enabled):
        self.wall.bing_at_login.setChecked(enabled)
        self.publish()
        return self.wall.bing_at_login.isChecked() == enabled

    @Slot(str)
    def refreshModels(self, address):
        if self.page.ollama_refresh.isEnabled():
            self.page.ollama_url.setText(address)
            self.page.refresh_ollama_models()
            self.publish()

    @Slot(str, str, str, str, str, str, result=bool)
    def saveAI(self, provider, url, model, secret, address, local_model):
        p = self.page
        if provider not in ("api", "ollama"):
            return False
        p.ai_provider.setCurrentIndex(p.ai_provider.findData(provider))
        p.url.setText(url)
        p.model.setText(model)
        p.secret.setText(secret)
        p.ollama_url.setText(address)
        p.ollama_model.setCurrentIndex(p.ollama_model.findData(local_model))
        result = bool(p.save_ai())
        self.publish()
        return result

    @Slot(bool, bool, bool, bool, bool, "QVariantMap", bool, result=bool)
    def saveGoose(self, enabled, weekends, debug, keyboard, stock, motion, motion_only):
        g = self.goose
        if not g.goose_controls.isEnabled():
            return False
        for key, (control, scale) in g.goose_motion.items():
            value = motion.get(key)
            if type(value) not in (int, float) or not GOOSE_MOTION[key][2] <= value * scale <= GOOSE_MOTION[key][3]:
                return False
        if motion["desktop_goose_rest_min_ms"] > motion["desktop_goose_rest_max_ms"]:
            return False
        g.goose_stock_stop.setChecked(stock)
        for key, (control, scale) in g.goose_motion.items():
            control.setValue(round(motion[key]) if scale == 1 else motion[key])
        if motion_only:
            result = g.save_goose_motion()
        else:
            g.goose_enabled.setChecked(enabled)
            g.goose_weekends.setChecked(weekends)
            g.goose_debug.setChecked(debug)
            g.touch_keyboard.setChecked(keyboard)
            result = g.save()
        self.publish()
        return bool(result)


def load_local_view(parent, path, name, make_bridge):
    if (QWebEngineView is None or QApplication.platformName() in {"offscreen", "minimal"}
            or not path.is_file()):
        return None, None
    resource = QFile(":/qtwebchannel/qwebchannel.js")
    if not resource.open(QIODevice.OpenModeFlag.ReadOnly):
        return None, None
    script = QWebEngineScript()
    script.setName("SettingsWebChannel")
    script.setSourceCode(bytes(resource.readAll()).decode("utf-8"))
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    view = QWebEngineView(parent)
    view.setAcceptDrops(False)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    view.hide()
    bridge = make_bridge(view)
    channel = QWebChannel(view)
    channel.registerObject(name, bridge)
    page = view.page()
    page.setWebChannel(channel)
    page.scripts().insert(script)
    settings = view.settings()
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
    local = QUrl.fromLocalFile(str(path))

    def restrict(request):
        if request.url() != local:
            request.reject()

    page.navigationRequested.connect(restrict)
    view.setUrl(local)
    return view, bridge


def load_settings_controls(parent, path, page):
    return load_local_view(parent, path, "settings", lambda view: SettingsBridge(view, page))
