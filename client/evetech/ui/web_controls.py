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
    state = Signal(str, bool, str, bool)
    available = Signal()
    section_requested = Signal(str)
    monitoring_changed = Signal(bool)
    examples_requested = Signal()
    appearance_requested = Signal()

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
    def saveAppearance(self):
        self.appearance_requested.emit()


def load_settings_controls(parent, path):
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
    view.setFixedHeight(154)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    view.hide()
    bridge = SettingsBridge(view)
    channel = QWebChannel(view)
    channel.registerObject("settings", bridge)
    page = view.page()
    page.setWebChannel(channel)
    page.scripts().insert(script)
    settings = view.settings()
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
    view.setUrl(QUrl.fromLocalFile(str(path)))
    return view, bridge
