"""Exercise the packaged EveTech helper against Windows desktop input controls."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import ImageGrab
import win32gui
from pywinauto import Desktop, mouse

from preview import control, scroll_to_button, wait_for

report = Path(os.environ["QA_REPORT"])
user = ctypes.windll.user32
FIXTURE_TITLE = "EveTech Windows keyboard check"


def visible_keyboard():
    for name in ("OSKMainClass", "IPTip_Main_Window", "IPTipHost"):
        handle = win32gui.FindWindow(name, None)
        if not handle or not win32gui.IsWindowVisible(handle) or not user.IsWindowEnabled(handle):
            continue
        left, top, right, bottom = win32gui.GetWindowRect(handle)
        if left < user.GetSystemMetrics(0) and top < user.GetSystemMetrics(1) and right > 0 and bottom > 0:
            return name, handle
    handle = win32gui.FindWindow(None, "EveTech · 屏幕键盘")
    if handle and win32gui.IsWindowVisible(handle):
        return "EveTechKeyboard", handle
    return None


def expect_open(name):
    keyboard = wait_for(visible_keyboard, 16)
    if not keyboard:
        windows = []

        def describe(handle, _):
            if win32gui.IsWindowVisible(handle):
                windows.append((win32gui.GetClassName(handle), win32gui.GetWindowText(handle)))
        win32gui.EnumWindows(describe, None)
        print("Visible windows:", windows, flush=True)
    assert keyboard, f"Keyboard did not appear for {name}"
    print(f"{name}: {keyboard[0]} appeared at {win32gui.GetWindowRect(keyboard[1])}", flush=True)
    return keyboard


def expect_closed(name):
    assert wait_for(lambda: not visible_keyboard(), 8), f"Keyboard stayed open after {name}"
    time.sleep(.4)
    assert not visible_keyboard(), f"Keyboard reopened after {name}"
    print(f"{name}: keyboard stayed closed", flush=True)


def run(executable):
    app = subprocess.Popen([str(executable)], cwd=executable.parent)
    fixture = None
    try:
        desktop = Desktop(backend="uia")
        eve_window = desktop.window(title_re=r"^EveTech.*")
        eve_window.wait("visible", timeout=35)
        eve_window.maximize()
        control(eve_window, "设置").click_input()
        assert wait_for(lambda: control(eve_window, "Touch keyboard helper is ready."), 18), "Keyboard helper did not initialize"
        scroll_to_button(eve_window, "刷新模型")
        editors = eve_window.descendants(control_type="Edit")
        editor = next(item for item in editors if item.is_visible() and "11434" in item.get_value())
        editor.click_input()
        expect_open("EveTech Qt endpoint field")
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-keyboard-qt.png")
        fixture = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass",
             "-File", str(Path(__file__).with_name("keyboard-fixture.ps1"))],
        )
        window = desktop.window(title=FIXTURE_TITLE)
        window.wait("visible", timeout=15)
        window.set_focus()
        blur = control(window, "Leave editor")
        blur.click_input()
        expect_closed("switching from EveTech to a button in another app")

        plain = window.child_window(title="Single line", control_type="Edit").wrapper_object()
        rich = window.child_window(title="Rich text", control_type="Edit").wrapper_object()
        readonly = window.child_window(title="Read only", control_type="Edit").wrapper_object()
        plain.click_input()
        keyboard_class, handle = expect_open("external single-line Edit")
        assert win32gui.GetForegroundWindow() == window.handle, "The keyboard stole focus from the editor"
        if keyboard_class == "OSKMainClass":
            key = next((item for item in desktop.window(handle=handle).descendants(control_type="Button")
                        if item.window_text().casefold() == "a"), None)
            assert key is not None, "The on-screen keyboard did not expose its A key"
            key.click_input()
        else:
            left, top, right, bottom = win32gui.GetWindowRect(handle)
            # The runner uses the default US docked layout. Tap the visible A key.
            mouse.click(coords=(left + (right - left) // 8, top + (bottom - top) // 2))
        assert wait_for(lambda: plain.get_value().casefold() == "a", 4), "The on-screen key did not type"
        assert visible_keyboard(), "Using the keyboard closed it"
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-keyboard-native.png")
        print("The Windows on-screen A key typed into the original editor.", flush=True)

        rich.click_input()
        expect_open("switching directly to a multiline RichEdit field")
        assert win32gui.GetForegroundWindow() == window.handle
        readonly.click_input()
        expect_closed("focusing a read-only field")
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-keyboard-closed.png")
        rich.click_input()
        expect_open("returning to the same multiline field")
        blur.click_input()
        expect_closed("clicking away within the same window")
        caret = control(window, "Custom caret")
        assert caret is not None
        caret.click_input()
        expect_open("custom Win32 caret with no editable automation pattern")
        blur.click_input()
        expect_closed("leaving the custom caret")
        win32gui.PostMessage(window.handle, 0x0010, 0, 0)
        fixture.wait(timeout=5)
    except Exception:
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-keyboard-failure.png")
        raise
    finally:
        if fixture and fixture.poll() is None:
            fixture.terminate()
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=5)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
