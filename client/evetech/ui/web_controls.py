"""Connect the upstream Liquid Glass controls to local settings."""

import json
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QUrl, QTimer, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from .. import VERSION, wallpaper
from ..providers import PRESETS
from ..desktop_goose import GOOSE_MOTION
from ..goose_install import GOOSE_PAGE
from .theme import THEMES
from .workspace import Workspace

from .weblayer import WebLayer, webview2_available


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
        # The page can announce readiness while start_controls() is still wiring
        # signals, so remember it and let the page catch up after connecting.
        self.ready_seen = True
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
                     g.goose_status, g.goose_availability, g.goose_motion_status, g.wander_status, w.wallpaper_status):
            item.textChanged.connect(self.schedule)
        for item in (g.goose_enabled, g.goose_debug, g.goose_weekends, g.goose_stock_stop,
                     g.touch_keyboard, w.bing_at_login, p.monitor):
            item.toggled.connect(self.schedule)
        for item in (g.goose_controls, g.goose_choose, w.aurora_apply, p.ollama_refresh,
                     p.update_button, p.local_button):
            item.installEventFilter(self)
        for item in (g.goose_progress, *(c for c, scale in g.goose_motion.values())):
            item.valueChanged.connect(self.schedule)
        p.update_progress.valueChanged.connect(self.schedule)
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
        # Never push state from inside a WebView2 bridge callback: dispatching a
        # WebView2 event there needs the message loop the call is blocking.
        if getattr(self, "_push_pending", False):
            return
        self._push_pending = True
        QTimer.singleShot(0, self._publish_now)

    def _publish_now(self):
        self._push_pending = False
        p = self.page
        if not p.using_web():
            return
        g, w = self.goose, self.wall
        if p.window().current_key == "goose" and self.parent().isVisible():
            if not self.rescan.isActive():
                self.rescan.start()
                g.refresh_goose_availability()
        else:
            self.rescan.stop()
        combo = p.ollama_model
        color = p.app.palette().window().color()
        theme = p.values.get("theme", "light")
        ai = p.ai_public_state()
        state = {
            "workspace": self.workspace.snapshot(),
            "section": p.active_section, "location": p.location, "version": VERSION,
            "theme": p.theme.currentData(), "material": p.material.currentData(),
            "themes": [{"value": key, "label": name, "colors": colors}
                       for key, (name, colors) in THEMES.items()],
            "palette": THEMES.get(theme, THEMES["light"])[1],
            "background": color.name(), "dark": color.lightness() < 128,
            "monitor": p.monitor.isChecked(), "etw": p.media_etw.isChecked(),
            "memory": p.memory_alerts.isChecked(), "threshold": p.threshold.value(),
            "popupSeconds": p.popup_seconds.value(), "popupMin": p.popup_seconds.minimum(),
            "popupMax": p.popup_seconds.maximum(),
            "startup": p.startup.isChecked(), "path": p.path.text(),
            "eventLog": p.event_log_status.text(), "detected": p.detected.text(),
            "presets": [{"value": key, "label": name, "url": url, "model": model}
                        for key, (name, url, model) in PRESETS.items()],
            "provider": p.ai_provider.currentData(), "url": p.url.text(), "model": p.model.text(),
            "ollama": p.ollama_url.text(), "ollamaModel": combo.currentData() or "",
            "models": [{"value": combo.itemData(i), "label": combo.itemText(i)}
                       for i in range(combo.count())],
            "aiStatus": p.ai_status.text(), "localStatus": p.ollama_status.text(),
            "aiProviders": ai["providers"], "aiCurrent": ai["current"], "aiCatalog": ai["catalog"],
            "aiProtocols": ai["protocols"], "aiRetries": ai["retries"],
            "aiInputTypes": ai["input_types"], "aiThinkingLevels": ai["thinking_levels"],
            "aiAccount": ai["account"], "aiError": ai["error"],
            "readingModels": not p.ollama_refresh.isEnabled(),
            "auto": p.auto_check.isChecked(), "updateLabel": p.update_current.text(),
            "updateStatus": p.update_status.text(), "updateAction": p.update_button.text(),
            "updating": not p.update_button.isEnabled(),
            "updateDownloading": not p.update_progress.isHidden(),
            "updateProgress": p.update_progress.value(), "updateProgressMax": p.update_progress.maximum(),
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
        }
        # The bundled document renders only these allowlisted values; user-entered
        # paths and provider labels travel as plain JSON, never as script text.
        payload = json.dumps(state)
        if payload != self.last_payload:
            self.last_payload = payload
            self.parent().push_state(state)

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
        if not self.page.controls_painted and self.page.using_web():
            self.page.controls_painted = True
            self.page.select_surface()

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

    @Slot(int, bool, bool, str, bool, int, result=bool)
    def saveMonitor(self, threshold, etw, memory, path, startup, seconds=None):
        return self.page.save_web_monitoring(threshold, etw, memory, path, startup, seconds)

    @Slot(bool, result=bool)
    def saveMemory(self, enabled):
        p = self.page
        values = {"memory_alerts": "1" if enabled else "0"}
        if not p.save_values(values):
            return False
        p.values.update(values)
        p.memory_alerts.setChecked(enabled)
        if p.on_runtime_changed:
            p.on_runtime_changed(values)
        self.publish()
        return True

    @Slot(bool, result=bool)
    def saveKeyboard(self, enabled):
        g = self.goose
        previous = g.touch_keyboard.isChecked()
        g.touch_keyboard.setChecked(enabled)
        result = g.save_keyboard()
        if not result:
            g.touch_keyboard.setChecked(previous)
        self.publish()
        return result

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
        if provider not in PRESETS:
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

    @Slot(str, "QVariantMap", str, bool, result="QVariantMap")
    def saveAIProvider(self, profile_id, data, secret, clear_key=False):
        result = bool(self.page.ai_save_provider(profile_id, data, secret, clear_key))
        self.publish()
        return {"ok": result, "message": self.page.ai_status.text()}

    @Slot(str, result="QVariantMap")
    def deleteAIProvider(self, profile_id):
        result = bool(self.page.ai_delete_provider(profile_id))
        self.publish()
        return {"ok": result, "message": self.page.ai_status.text()}

    @Slot(str, str, result="QVariantMap")
    def selectAIModel(self, provider_id, model_id):
        result = bool(self.page.ai_select_model(provider_id, model_id))
        self.publish()
        return {"ok": result, "message": self.page.ai_status.text()}

    @Slot(str, "QVariantMap", str, result="QVariantMap")
    def discoverAIModels(self, profile_id, data, secret):
        result = self.page.ai_discover_models(profile_id, data, secret)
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


def load_settings_controls(parent, path, page):
    """Render the glass settings document in the system WebView2 runtime."""
    if (not webview2_available() or QApplication.platformName() in {"offscreen", "minimal"}
            or not Path(path).is_file()):
        return None, None
    layer = WebLayer(parent, lambda view: SettingsBridge(view, page))
    if not layer.start(Path(path)):
        layer.stop()
        layer.deleteLater()
        return None, None
    return layer, layer.bridge
