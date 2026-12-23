"""Project the current page's public controls into the bundled glass UI.

The capability table is rebuilt from the active body. Neither arbitrary Qt
objects, callables, URLs, file paths from list data nor dialog children can be
requested by the web client.
"""

from itertools import count
from weakref import WeakKeyDictionary, WeakSet

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QProgressBar, QPushButton,
                               QSpinBox, QVBoxLayout)
from shiboken6 import isValid

from .tuner_controls import Equalizer, Fader, Response
from .widgets import StatusLabel
from .window import HEADER_ROUTES, MODULES, NAV, Page


class Workspace:
    def __init__(self, window, changed):
        self.window = window
        self.changed = changed
        self.serial = count(1)
        self.bound = WeakSet()
        self.wallpaper_images = WeakKeyDictionary()
        self.targets = {}
        self.active = None
        self.crossing = {}
        for page, _ in window.pages.values():
            if isinstance(page, Page):
                page.content_changed.connect(lambda current=page: self.invalidated(current))
        bar = window.account_bar
        for item in (bar.primary, bar.secondary):
            item.textChanged.connect(changed)
        window.pages["account"][0].cooldown.timeout.connect(changed)

    def invalidated(self, page):
        # Rebuilt panels must reject queued commands for the removed buttons.
        if self.active is page:
            self.targets.clear()
            self.changed()

    def snapshot(self):
        window = self.window
        key = window.current_key
        bar = window.account_bar
        if self.active is window.pages["account"][0] and key != "account":
            self.active.code.clear()
            self.active.phone.clear()
        previous = self.active
        self.targets.clear()
        self.active = page = window.pages[key][0]
        state = {
            "route": key,
            "header": [{"value": k, "label": name} for k, name in NAV if k in HEADER_ROUTES],
            "rail": [{"value": k, "label": name} for k, name, _ in MODULES if k in window.rail_modules],
            "account": [bar.primary.text(), bar.secondary.text(), bar.action.text()],
            "capture": window.capture_button is not None and window.capture_button.isEnabled(),
        }
        # Goose and the wallpaper manager are ordinary modules: the web shell
        # projects their live widgets like every other page.
        if isinstance(page, Page) and key != "settings":
            state["page"] = self.describe(page)

        # Project only the intervening controls. Never navigate, run refresh_on_open,
        # register actions, or open native windows on the way to another page.
        if previous is not page:
            self.crossing = {}
            if key == "transfer" or ("transfer" in window.pages and previous is window.pages["transfer"][0]):
                # The native transfer page never plays the web slide animation.
                state["crossing"] = self.crossing
                return state
            for group in (state["header"], state["rail"]):
                routes = [item["value"] for item in group]
                if key not in routes:
                    continue
                origin = next((i for i, k in enumerate(routes) if window.pages[k][0] is previous), None)
                if origin is not None:
                    low, high = sorted((origin, routes.index(key)))
                    for name in routes[low + 1:high]:
                        middle = window.pages[name][0]
                        if isinstance(middle, Page) and name not in ("account", "goose", "wallpaper"):
                            self.crossing[name] = self.describe(middle, preview=True)
        state["crossing"] = self.crossing
        return state

    def describe(self, page, preview=False):
        return {"title": page.heading, "detail": page.description,
                "body": self.layout(page.body, preview), "stage": getattr(page, "stage", 0)}

    def bind(self, widget):
        # Stable across status updates, distinct across page/controller rebuilds.
        if not hasattr(widget, "_workspace_key"):
            widget._workspace_key = str(next(self.serial))
        key = widget._workspace_key
        self.targets[key] = widget
        return key

    def layout(self, layout, preview):
        children = []
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item.layout() is not None:
                node = self.layout(item.layout(), preview)
            elif item.widget() is not None and not item.widget().isHidden():
                node = self.control(item.widget(), preview)
            else:
                continue
            if node:
                if isinstance(layout, QHBoxLayout) and layout.stretch(i):
                    node["grow"] = True
                children.append(node)
        if not children:
            return None
        kind = "grid" if isinstance(layout, QGridLayout) else "row" if isinstance(layout, QHBoxLayout) else "column"
        block = {"kind": kind, "children": children}
        if isinstance(layout, QGridLayout):
            positions = []
            for i in range(layout.count()):
                row, column, _row_span, _column_span = layout.getItemPosition(i)
                positions.append({"row": row, "column": column})
            block["positions"] = positions
        if isinstance(layout, QVBoxLayout) and getattr(layout.parent(), "objectName", lambda: "")() == "WallpaperPreviewDetails":
            block["kind"] = "wallpaper-details"
        return block

    def control(self, widget, preview):
        w = widget
        role = w.property("role") or ""
        if isinstance(w, QLabel):
            if w.objectName() == "WallpaperPreview":
                pixmap = w.pixmap()
                if pixmap is not None and not pixmap.isNull():
                    # A status change should not recompress every visible thumbnail.
                    cached = self.wallpaper_images.get(w)
                    if cached and cached[0] == pixmap.cacheKey():
                        return cached[1]
                    image = pixmap.toImage().scaled(320, 180, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                     Qt.TransformationMode.SmoothTransformation)
                    buffer = QBuffer()
                    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                    image.save(buffer, "JPEG", 76)
                    import base64
                    encoded = base64.b64encode(bytes(buffer.data())).decode("ascii")
                    result = {"kind": "image", "data": encoded, "mime": "image/jpeg",
                              "width": image.width(), "height": image.height()}
                    self.wallpaper_images[w] = (pixmap.cacheKey(), result)
                    return result
                return {"kind": "image", "data": "", "width": 0, "height": 0}
            if not preview and isinstance(w, StatusLabel) and w not in self.bound:
                w.textChanged.connect(self.changed)
                self.bound.add(w)
            if w.property("glyph"):
                return {"kind": "icon", "name": w.property("glyph")}
            if not w.text():
                return None
            return {"kind": "text", "role": role, "text": w.text(), "status": w.property("status")}
        if w.objectName() == "Rule":
            return {"kind": "rule"}
        if isinstance(w, QProgressBar):
            return {"kind": "progress", "value": w.value(), "max": w.maximum(),
                    "label": w.accessibleName()}
        if isinstance(w, Response):
            return {"kind": "response", **w.plot}
        if isinstance(w, Equalizer):
            return {"kind": "curve", "bands": [self.control(fader, preview) for fader in w.bands]}
        if w.layout() and not isinstance(w, (QListWidget, QComboBox)):
            block = self.layout(w.layout(), preview)
            if block and w.property("wallpaperTile"):
                block["kind"] = "wallpaper-tile"
            elif block and w.objectName() == "Panel":
                block["kind"] = "panel"
            elif block and w.objectName() == "WallpaperDetails":
                block["kind"] = "wallpaper-details"
            elif block and w.objectName() == "WallpaperPreviewGrid":
                block["kind"] = "grid"
                block["previewGrid"] = True
            elif block and w.objectName() == "WallpaperTile":
                block["kind"] = "wallpaper-tile"
            elif block and w.objectName() == "OnlineWallpapers":
                block["kind"] = "wallpaper-online"
            if block and w.property("severity"):
                block["severity"] = w.property("severity")
            return block
        data = {"disabled": not w.isEnabled(), "label": w.accessibleName(), "hint": w.toolTip()}
        if isinstance(w, Fader):
            data.update(kind="fader", min=w.minimum(), max=w.maximum(), value=w.value(), hz=w.frequency)
        elif isinstance(w, QPushButton):
            data.update(kind="button", text=w.text(), role=role)
        elif isinstance(w, QCheckBox):
            data.update(kind="switch", text=w.text(), checked=w.isChecked())
        elif isinstance(w, QComboBox):
            data.update(kind="select", choices=[w.itemText(i) for i in range(w.count())],
                        value=w.currentIndex())
        elif isinstance(w, QLineEdit):
            if self.active is self.window.pages["account"][0] and w in (self.active.phone, self.active.code):
                # Sign-in fields are write-only across the bridge, including the one-time code.
                data.update(kind="field", name="phone" if w is self.active.phone else "code",
                            label=w.placeholderText())
            elif w.echoMode() != QLineEdit.EchoMode.Normal:
                return None  # Never project passwords or API keys.
            else:
                data.update(kind="field", value=w.text(), label=w.accessibleName() or w.placeholderText())
        elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
            data.update(kind="field", value=str(w.value()), label=w.accessibleName(),
                        numeric=True, suffix=w.suffix())
        elif isinstance(w, QListWidget):
            data.update(kind="list", value=w.currentRow(),
                        choices=[{"text": w.item(i).text(),
                                  "disabled": not bool(w.item(i).flags() & Qt.ItemFlag.ItemIsEnabled)}
                                 for i in range(w.count())])
        elif self.active is self.window.pages["account"][0] and w in (self.active.phone, self.active.code):
            # Sign-in fields are write-only across the bridge, including the one-time code.
            data.update(kind="field", name="phone" if w is self.active.phone else "code",
                        label=w.placeholderText())
        else:
            return None
        return dict(data, id="" if preview else self.bind(w))

    def perform(self, route, key, verb, value):
        w = self.targets.get(key)
        if (w is None or not isValid(w) or self.window.current_key != route
                or self.active is not self.window.pages[route][0] or not w.isEnabled()
                or not w.isVisibleTo(self.active)):
            return False
        if isinstance(w, Fader) and route == "audio" and verb == "adjust":
            if len(value) > 4 or not value.removeprefix("-").isdecimal():
                return False
            number = int(value)
            if not w.minimum() <= number <= w.maximum():
                return False
            w.setValue(number)
        elif isinstance(w, QPushButton) and verb == "press":
            w.click()
        elif isinstance(w, QCheckBox) and verb == "switch" and value in ("1", "0"):
            w.setChecked(value == "1")
        elif isinstance(w, (QListWidget, QComboBox)) and value.isdecimal() and len(value) < 8:
            index = int(value)
            if index >= w.count():
                return False
            if isinstance(w, QComboBox) and verb == "select":
                w.setCurrentIndex(index)
            elif isinstance(w, QListWidget) and verb in ("select", "open"):
                item = w.item(index)
                if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
                    return False
                w.setCurrentRow(index)
                if verb == "open":
                    if route == "history":
                        w.itemActivated.emit(item)
                    else:
                        w.itemDoubleClicked.emit(item)
            else:
                return False
        elif verb == "input" and isinstance(w, QLineEdit):
            if len(value) > 260:
                return False
            w.setText(value)
            w.editingFinished.emit()
        elif verb == "input" and isinstance(w, (QSpinBox, QDoubleSpinBox)):
            try:
                number = float(value)
            except ValueError:
                return False
            w.setValue(round(number) if isinstance(w, QSpinBox) else number)
        elif route == "account" and verb == "input" and w in (self.active.phone, self.active.code):
            if len(value) > 32:
                return False
            w.setText(value)
            return True
        else:
            return False
        self.changed()
        return True
