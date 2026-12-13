from functools import lru_cache

from PySide6.QtGui import QColor, QFontDatabase, QPalette

FONT = "'Segoe UI', 'Microsoft YaHei UI'"

@lru_cache(maxsize=1)
def classic_font():
    # Use one installed UI face for CJK, Latin and numbers, including painted controls.
    families = set(QFontDatabase.families())
    for face in ("Microsoft YaHei UI", "微软雅黑 UI", "Microsoft YaHei", "微软雅黑",
                 "Noto Sans CJK SC", "Source Han Sans SC", "Noto Sans SC", "PingFang SC"):
        if face in families:
            return f"'{face}'"
    return FONT


BASE = """
* {{ font-family: {font}; font-size: 14px; }}
QWidget {{ color: {ink}; }}
QMainWindow, QWidget#Root, QScrollArea, QWidget#Page {{ background: {bg}; }}
QWidget#Rail {{ background: {rail}; border-right: 1px solid {line}; }}
QWidget#Bar {{ background: {panel}; border-bottom: 1px solid {line}; }}
QFrame#SegmentBar {{ background: {rail}; border: 1px solid {line}; border-radius: 19px; }}
QFrame#Panel {{ background: {panel}; border: 1px solid {line}; border-radius: 12px; }}
QFrame#Rule {{ background: {line}; max-height: 1px; border: 0; }}
/* ---- 弹窗与浮层：必须显式给底色，否则深色主题下会沿用系统浅色底而字已变浅 ---- */
QDialog, QMessageBox, QInputDialog, QProgressDialog, QFileDialog {{ background: {bg}; color: {ink}; }}
QMessageBox QLabel, QDialog QLabel {{ color: {ink}; background: transparent; }}
QMessageBox QPushButton, QDialog QPushButton {{ min-width: 76px; }}
QMenu {{ background: {panel}; border: 1px solid {line}; padding: 5px; }}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: 6px; color: {ink}; }}
QMenu::item:selected {{ background: {selected}; color: {accent}; }}
QMenu::separator {{ height: 1px; background: {line}; margin: 4px 8px; }}
QToolTip {{ background: {panel}; color: {ink}; border: 1px solid {line}; padding: 6px 8px; }}
QStatusBar {{ background: {panel}; color: {muted}; border-top: 1px solid {line}; }}
QStatusBar::item {{ border: 0; }}
QLabel[role="brand"] {{ font-size: 23px; font-weight: 700; }}
QLabel[role="title"] {{ font-size: 29px; font-weight: 700; }}
QLabel[role="heading"] {{ font-size: 18px; font-weight: 700; }}
QLabel[role="strong"] {{ font-weight: 650; }}
QLabel[role="muted"], QLabel[role="small"], QLabel[role="railLabel"] {{ color: {muted}; }}
QLabel[role="small"], QLabel[role="railLabel"], QLabel[role="tag"] {{ font-size: 12px; }}
QLabel[role="tag"] {{ font-weight: 700; color: {accent}; }}
QLabel[role="avatar"] {{ border-radius: 15px; background: {selected}; color: {accent};
  font-size: 12px; font-weight: 700; }}
QLabel[status="ok"] {{ color: {good}; }}
QLabel[status="warning"] {{ color: {warn}; }}
QLabel[status="problem"] {{ color: {bad}; }}
QLabel[status="unknown"] {{ color: {muted}; }}
QPushButton {{ background: {panel}; border: 1px solid {line}; border-radius: 7px;
  padding: 8px 13px; min-height: 20px; font-weight: 550; }}
QPushButton:hover {{ background: {hover}; border-color: {edge}; }}
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QListWidget:focus {{ border-color: {accent}; }}
QPushButton:disabled {{ color: {muted}; background: {rail}; }}
QPushButton[role="primary"] {{ background: {solid}; border-color: {solid}; color: #fff; }}
QPushButton[role="primary"]:hover {{ background: {solid_hover}; border-color: {solid_hover}; }}
QPushButton[role="primary"]:disabled {{ background: {rail}; border-color: {line}; color: {muted}; }}
QPushButton[role="nav"] {{ text-align: left; padding: 8px 12px; background: transparent;
  border: 1px solid transparent; color: {nav}; }}
QPushButton[role="nav"]:hover {{ background: {hover}; }}
QPushButton[role="nav"]:checked {{ background: {selected}; color: {accent}; font-weight: 700; }}
QPushButton[role="segment"] {{ background: transparent; border: 1px solid transparent;
  border-radius: 16px; padding: 5px 11px; color: {muted}; }}
QPushButton[role="segment"]:hover {{ color: {ink}; background: {hover}; }}
QPushButton[role="segment"]:checked {{ color: {ink}; background: {panel}; }}
QPushButton[role="segment"]:focus {{ border-color: {accent}; }}
QPushButton[role="link"] {{ background: transparent; border-color: transparent; color: {accent}; }}
QPushButton[role="link"]:hover {{ background: {hover}; }}
QPushButton[role="account"] {{ text-align: left; padding: 5px 11px; border-radius: 9px; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {edge}; min-height: 32px; border-radius: 3px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QLineEdit, QComboBox, QListWidget, QPlainTextEdit {{
  background: {panel}; border: 1px solid {line}; border-radius: 7px; padding: 8px; }}
QComboBox QAbstractItemView {{ background: {panel}; color: {ink}; selection-background-color: {selected}; }}
QListWidget::item {{ padding: 7px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {selected}; color: {accent}; }}
QProgressBar {{ background: {line}; border: 0; border-radius: 3px; min-height: 6px; max-height: 6px; }}
QProgressBar::chunk {{ background: {solid}; border-radius: 3px; }}
QRadioButton, QCheckBox {{ spacing: 8px; padding: 4px; }}
QTabWidget::pane {{ border: 0; }}
QTabBar::tab {{ background: {panel}; padding: 9px 14px; border-bottom: 2px solid {line}; }}
QTabBar::tab:selected {{ color: {accent}; border-bottom-color: {accent}; }}
"""

LIGHT = dict(ink="#151517", bg="#f8f8fa", rail="#eeeef1", line="#e2e2e6", panel="#fefeff",
             muted="#60606a", accent="#414147", solid="#27272b", solid_hover="#404047",
             good="#126845", warn="#854e08", bad="#ae3232", hover="#ededf2", edge="#c4c4cc",
             selected="#eaeaf0", nav="#51515c")
DARK = dict(ink="#f3f3f6", bg="#141416", rail="#232326", line="#363639", panel="#1d1d20",
            muted="#adadb5", accent="#d5d5dd", solid="#48484f", solid_hover="#585860",
            good="#78d9aa", warn="#ffd18b", bad="#ffa5a5", hover="#2c2c31", edge="#595960",
            selected="#37373d", nav="#c7c7ce")

THEMES = {
    "light": ("银灰", LIGHT),
    "dark": ("曜黑", DARK),
    "pine": ("松林", dict(LIGHT, ink="#172f28", bg="#eef5ef", rail="#e5efe8", line="#d3e3d8",
                         panel="#fbfffc", muted="#4b645a", accent="#185e46", solid="#21674d",
                         solid_hover="#174f3a", hover="#e9f4ec", edge="#a9c8b4", selected="#d8ece0", nav="#35584c")),
    "sand": ("暖砂", dict(LIGHT, ink="#392b22", bg="#f7f1e8", rail="#f0e7d9", line="#e6d8c8",
                         panel="#fffaf3", muted="#6d5b4d", accent="#8a461f", solid="#8d4626",
                         solid_hover="#773719", hover="#f6ebdc", edge="#ceb69e", selected="#f1dfcb", nav="#624b3b")),
    "graphite": ("石墨", dict(DARK, ink="#eeeefa", bg="#171820", rail="#1d1e29", line="#3c3c4d",
                             panel="#252632", muted="#bbbac9", accent="#c4b9ff", solid="#5c49a4",
                             solid_hover="#6956b7", hover="#343346", edge="#5e5b75", selected="#3e365b", nav="#dedbea")),
}

CLASSIC = """
QWidget#Rail {{ background: {panel}; border-right: 1px solid {line}; }}
QLabel[role="railLabel"] {{ font-weight: 600; font-size: 13px; }}
QLabel[role="brand"] {{ font-size: 22px; font-weight: 700; }}
QLabel[role="small"] {{ font-size: 13px; }}
QLabel#RailVersion {{ font-size: 12px; }}
QLabel[role="title"] {{ font-size: 28px; font-weight: 600; }}
QLabel[role="heading"] {{ font-size: 18px; font-weight: 600; }}
QFrame#Panel {{ background: {panel}; border: 1px solid {line}; border-radius: 16px; }}
QFrame#SegmentBar {{ background: {rail}; border: 1px solid {line}; border-radius: 13px; }}
QLabel[role="strong"] {{ font-weight: 600; }}
QPushButton {{ font-weight: 400; min-height: 22px; padding: 8px 14px; border-radius: 10px; }}
QPushButton:pressed {{ background: {selected}; }}
QPushButton[role="primary"]:enabled {{ padding: 8px 17px; font-weight: 600; }}
QPushButton[role="primary"]:pressed {{ background: {solid}; }}
QPushButton[role="nav"] {{ padding: 11px 13px; border-radius: 10px; }}
QPushButton[role="nav"]:checked {{ font-weight: 600; background: {selected}; color: {ink}; border-color: {line}; }}
QPushButton[role="segment"] {{ border-radius: 9px; padding: 6px 12px; color: {nav}; font-weight: 400; }}
QPushButton[role="segment"]:checked {{ background: {panel}; color: {ink}; border-color: {line}; font-weight: 600; }}
QFrame#SegmentBar[sections="true"] {{ background: transparent; border: none; border-bottom: 1px solid {line}; border-radius: 0; }}
QFrame#SegmentBar[sections="true"] QPushButton {{ border-radius: 0; padding: 7px 6px;
  border: none; border-bottom: 3px solid transparent; font-size: 15px; }}
QFrame#SegmentBar[sections="true"] QPushButton:checked {{ background: transparent; border-bottom-color: {accent}; color: {accent}; }}
QFrame#SegmentBar[sections="true"] QPushButton:hover {{ background: {hover}; }}
QFrame#SegmentBar[sections="true"] QPushButton:focus {{ background: {selected}; }}
QPushButton[role="segment"]:focus, QPushButton[role="nav"]:focus,
QPushButton[role="link"]:focus {{ border: 1px solid {accent}; }}
QLineEdit, QComboBox, QPlainTextEdit, QListWidget {{
  background: {bg}; border-radius: 9px; border: 1px solid {line}; padding: 8px 11px;
  selection-background-color: {selected}; selection-color: {ink};
}}
QComboBox, QLineEdit {{ min-height: 22px; }}
QSpinBox, QDoubleSpinBox {{ min-height: 34px; min-width: 90px; }}
QLineEdit:hover, QComboBox:hover {{ border-color: {edge}; }}
QComboBox[glassArrow="true"] {{ padding-right: 30px; }}
QComboBox[glassArrow="true"]::drop-down {{ width: 27px; border: none; }}
QComboBox[glassArrow="true"]::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{ padding: 4px; border: 1px solid {line}; outline: none; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QListWidget:focus {{
  border-color: {accent}; background: {panel}; }}
QCheckBox[glassSwitch="true"] {{ spacing: 12px; padding: 5px 1px; }}
QCheckBox[glassSwitch="true"]::indicator {{
  width: 40px; height: 25px; border: none; background: transparent; image: none;
}}
QScrollBar:vertical {{ width: 10px; }}
QScrollBar::handle:vertical:hover {{ background: {muted}; }}
QSlider:horizontal {{ min-height: 24px; }}
QSlider::groove:horizontal {{ height: 5px; border-radius: 2px; background: {line}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: {accent}; }}
QSlider::handle:horizontal {{ width: 18px; margin: -7px 0; border-radius: 9px; background: {accent}; }}
"""


GLASS = """
QMainWindow, QWidget#Root, QScrollArea, QWidget#Page {{ background: {canvas}; }}
QWidget#Rail {{ background: {well}; border-right: 1px solid {line}; }}
QWidget#Bar {{ background: {surface}; border-bottom: 1px solid {line}; }}
QLabel[role="railLabel"] {{ font-weight: 650; font-size: 13px; }}
QLabel[role="brand"] {{ font-size: 22px; }}
QLabel[role="heading"] {{ font-size: 18px; font-weight: 650; }}
QPushButton[role="nav"] {{ padding: 11px 15px; border-radius: 20px; }}
QPushButton[role="segment"] {{ padding: 8px 14px; border-radius: 18px; }}
QFrame#SegmentBar {{ border-radius: 23px; }}
QSlider:horizontal {{ min-height: 25px; }}
QSlider::groove:horizontal {{ height: 7px; border-radius: 3px; background: {line}; }}
QSlider::sub-page:horizontal {{ border-radius: 3px; background: {action_fill}; }}
QSlider::handle:horizontal {{ width: 23px; margin: -7px 0; border-radius: 10px;
  border: 1px solid {edge}; background: {surface}; }}
QSlider::handle:horizontal:hover {{ border-color: {accent}; }}
QFrame#Panel {{ background: {card}; border-radius: 21px; border-top-color: {rim}; }}
QFrame#SegmentBar {{ background: {well}; border-color: {line}; }}
QLabel[role="title"] {{ font-size: 29px; font-weight: 650; }}
QPushButton, QComboBox, QSpinBox, QDoubleSpinBox {{
  background: {surface}; border: 1px solid {line}; border-top-color: {rim}; border-radius: 18px;
}}
QLineEdit, QPlainTextEdit {{ border-radius: 13px; }}
QPushButton:hover, QComboBox:hover {{ background: {surface_hover}; }}
QPushButton:pressed {{ background: {well}; }}
QPushButton:disabled {{ background: {rail}; border-color: {line}; }}
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QListWidget:focus {{ border-color: {accent}; }}
QPushButton[role="primary"]:enabled {{ background: {action_fill}; border: 1px solid {action_edge}; }}
QPushButton[role="primary"]:enabled:hover {{ background: {action_hover}; }}
QPushButton[role="primary"]:enabled:pressed {{ background: {solid_hover}; }}
QPushButton[role="primary"]:enabled:focus {{ border-color: {accent}; }}
QPushButton[role="nav"]:checked {{ background: transparent; color: {ink}; }}
QPushButton[role="segment"]:checked, QPushButton[role="segment"]:checked:hover {{ background: transparent; }}
QPushButton[role="segment"]:focus, QPushButton[role="nav"]:focus, QPushButton[role="link"]:focus {{
  border: 1px solid {accent};
}}
QComboBox[glassArrow="true"] {{ padding-right: 28px; }}
QComboBox[glassArrow="true"]::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 27px;
  border: none; border-left: 1px solid {line}; margin: 5px 1px 5px 0; }}
QComboBox[glassArrow="true"]::down-arrow {{ image: none; }}
QLineEdit, QPlainTextEdit {{ background: {well}; selection-background-color: {selected}; selection-color: {ink}; }}
QSpinBox, QDoubleSpinBox {{ padding: 5px 7px; min-width: 50px; }}
QListWidget::item, QMenu::item {{ border-radius: 8px; }}
QMenu, QToolTip {{ background: {surface}; border-top-color: {rim}; }}
QMenu::item:selected, QListWidget::item:selected {{ background: {selection}; }}
QTabBar::tab {{ background: transparent; border: 1px solid transparent; border-radius: 9px; margin: 2px; }}
QTabBar::tab:selected {{ background: {selection}; border-color: {edge}; }}
QTabBar::tab:focus {{ border-color: {accent}; }}
QProgressBar {{ background: {well}; }}
QProgressBar::chunk {{ background: {action_fill}; }}
QScrollBar::handle:vertical {{ background: {scroll}; border-radius: 5px; }}
QCheckBox[glassSwitch="true"]::indicator {{
  width: 39px; height: 23px; border: none; background: transparent; image: none;
}}
"""


def glass_colors(colors):
    def slope(top, bottom):
        return f"qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom})"

    def lighter(key, value):
        return QColor(colors[key]).lighter(value).name()

    dark = QColor(colors["bg"]).lightness() < 128
    return dict(canvas=colors["bg"], card=slope(lighter("panel", 109), colors["panel"]), rim=lighter("edge", 108) if dark else "#ffffff",
                action_edge=lighter("solid", 126) if dark else colors["solid_hover"],
                surface=slope(lighter("panel", 118), colors["rail"]),
                surface_hover=slope(lighter("hover", 115), colors["hover"]),
                well=slope(colors["rail"], lighter("rail", 104)),
                selection=slope(lighter("selected", 118), colors["selected"]),
                scroll=slope(lighter("edge", 105), colors["edge"]),
                action_fill=slope(lighter("solid", 109), colors["solid"]),
                action_hover=slope(lighter("solid_hover", 115), colors["solid_hover"]))


GOOSE = dict(ink="#ffffff", bg="#171717", rail="#212121", line="#424242", panel="#242424",
             muted="#bfbfbf", accent="#ffa500", solid="#ffa500", solid_hover="#ffbf3d",
             good="#ffffff", warn="#ffbf3d", bad="#ffbf3d", hover="#333333", edge="#777777",
             selected="#523b18", nav="#eeeeee")


def apply_goose_theme(widget):
    widget.setPalette(palette_for(colors=GOOSE))
    widget.setStyleSheet(BASE.format(font=FONT, **GOOSE) + """
QPushButton[role="primary"]:enabled { color: #171717; }
QPushButton[role="primary"]:focus { border: 1px solid #ffffff; }
QCheckBox::indicator { width: 13px; height: 13px; border: 1px solid #808080; border-radius: 3px; background: #171717; }
QCheckBox::indicator:checked { border-color: #ffa500; background: #ffa500; }
QCheckBox::indicator:hover { border-color: #ffffff; }
QWidget#CaptureToolbar { background: #171717; border: 1px solid #666666; border-radius: 14px; }
QWidget#CaptureToolbar QLabel { background: transparent; }
""")


def palette_for(dark=False, *, colors=None):
    """和样式表同源的调色板。

    Windows 11 跟随系统深色时，Fusion 会自己换一套暗色调色板；只要有一处控件没被样式表覆盖，
    就会出现「深色窗口里冒出一个白底弹窗」。把调色板也一起设掉，原生绘制的部分（对话框窗口底、
    菜单、工具提示、状态栏）就始终跟主题一致。
    """
    colors = colors if colors is not None else DARK if dark else LIGHT
    role = QPalette.ColorRole
    palette = QPalette()
    palette.setColor(role.Window, QColor(colors["bg"]))
    palette.setColor(role.WindowText, QColor(colors["ink"]))
    palette.setColor(role.Base, QColor(colors["panel"]))
    palette.setColor(role.AlternateBase, QColor(colors["rail"]))
    palette.setColor(role.Text, QColor(colors["ink"]))
    palette.setColor(role.Button, QColor(colors["panel"]))
    palette.setColor(role.ButtonText, QColor(colors["ink"]))
    palette.setColor(role.BrightText, QColor(colors["bad"]))
    palette.setColor(role.Highlight, QColor(colors["selected"]))
    palette.setColor(role.HighlightedText, QColor(colors["ink"]))
    palette.setColor(role.ToolTipBase, QColor(colors["panel"]))
    palette.setColor(role.ToolTipText, QColor(colors["ink"]))
    palette.setColor(role.PlaceholderText, QColor(colors["muted"]))
    palette.setColor(role.Link, QColor(colors["accent"]))
    for disabled in (role.Text, role.ButtonText, role.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, disabled, QColor(colors["muted"]))
    return palette


def apply_theme(app, dark=False, *, glass=True, scheme=None):
    if not app.property("evetechFusion"):
        app.setStyle("Fusion")
        app.setProperty("evetechFusion", True)
    app.setProperty("evetechGlass", glass)
    colors = THEMES.get(scheme, THEMES["dark" if dark else "light"])[1]
    app.setPalette(palette_for(colors=colors))
    stylesheet = BASE.format(font=FONT if glass else classic_font(), **colors)
    if glass:
        stylesheet += GLASS.format(**colors, **glass_colors(colors))
    else:
        stylesheet += CLASSIC.format(**colors)
    if app.styleSheet() != stylesheet:
        app.setStyleSheet(stylesheet)
