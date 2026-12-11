"""Connect the upstream Liquid Glass controls to local settings."""

from PySide6.QtCore import QFile, QIODevice, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtWidgets import QApplication

try:
    from PySide6.QtWebChannel import QWebChannel
    from PySide6.QtWebEngineCore import QWebEngineScript, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None


class SettingsBridge(QObject):
    state = Signal("QVariantMap")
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
    view.setUrl(QUrl.fromLocalFile(str(path)))
    return view, bridge


def load_settings_controls(parent, path, page):
    view, bridge = load_local_view(parent, path, "settings", lambda view: SettingsBridge(view, page))
    if view is not None:
        view.setFixedHeight(398)
    return view, bridge
