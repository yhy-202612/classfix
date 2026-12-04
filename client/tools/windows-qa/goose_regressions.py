"""Exercise real clicks on stock Goose, the x64 keyboard bridge and slideshow transitions."""
import ctypes
from ctypes import wintypes
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import psutil
from PIL import ImageGrab
from pywinauto import Desktop, mouse
from pywinauto import keyboard as keys_input
import win32api
import win32con
import win32gui

from keyboard import expect_closed, visible_keyboard
from preview import control, current_app, report, scroll_to_button, stock_exe_sha, visible_goose, wait_for

CHAT = "EveTech · Ask Goose"
CHAT_KEYBOARD = "EveTech · 桌鹅键盘"


class GuiThreadInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("active", wintypes.HWND), ("focus", wintypes.HWND),
                ("capture", wintypes.HWND), ("menu", wintypes.HWND),
                ("move", wintypes.HWND), ("caret", wintypes.HWND), ("caret_rect", wintypes.RECT)]


def focused_handle():
    info = GuiThreadInfo()
    info.size = ctypes.sizeof(info)
    if ctypes.windll.user32.GetGUIThreadInfo(0, ctypes.byref(info)):
        return info.focus


def read_native_editor(handle):
    message = ctypes.windll.user32.SendMessageW
    message.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    message.restype = ctypes.c_ssize_t
    buffer = ctypes.create_unicode_buffer(120)
    message(handle, win32con.WM_GETTEXT, len(buffer), ctypes.addressof(buffer))
    return buffer.value


def window_description(handle):
    if not handle or not win32gui.IsWindow(handle):
        return handle
    return (handle, win32gui.GetClassName(handle), win32gui.GetWindowText(handle),
            win32gui.GetWindowRect(handle), win32gui.GetAncestor(handle, win32con.GA_ROOT))


def bubble():
    handle = win32gui.FindWindow(None, CHAT)
    if handle and win32gui.IsWindowVisible(handle):
        return Desktop(backend="uia").window(handle=handle)


def click_pet(pid, before):
    def click():
        frame = visible_goose(pid, before)
        if frame:
            mouse.move(coords=frame[2])
            time.sleep(.075)
            mouse.click(coords=frame[2])
        return bubble()

    result = wait_for(click, 12)
    assert result, "Clicking original Goose did not open the bubble"
    return result


def verify_bubble(app, baseline):
    chat = click_pet(app.pid, baseline)
    owner = win32gui.FindWindow(None, "EveTech · Desktop Goose")
    assert owner, "The stock Goose window is missing"
    assert win32gui.GetWindowLong(owner, win32con.GWL_EXSTYLE) & 0x0020, "Stock Goose still intercepts clicks"
    assert not ctypes.windll.user32.IsWindowEnabled(owner), "Stock Goose can still activate"
    time.sleep(.25)
    ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-chat.png")
    control(chat, "Type Question").click_input()
    assert wait_for(lambda: win32gui.GetForegroundWindow() == chat.handle, 4), "The chat did not receive focus"
    assert wait_for(lambda: control(chat, "Question"), 5), "The input button did not expand editing"
    def keyboard_handle():
        handle = win32gui.FindWindow(None, CHAT_KEYBOARD)
        return handle if handle and win32gui.IsWindowVisible(handle) else 0

    handle = wait_for(keyboard_handle, 5)
    assert handle, "The chat keyboard did not open"
    assert wait_for(lambda: win32gui.GetWindowRect(chat.handle)[3] <=
                    win32gui.GetWindowRect(handle)[1], 4), (win32gui.GetWindowRect(chat.handle), win32gui.GetWindowRect(handle))
    time.sleep(.25)
    field = chat.child_window(control_type="Edit", title="Question").wrapper_object()
    point = field.rectangle().mid_point()
    target = (point.x, point.y)
    print("Editor HWND, mouse target, hit HWND, focus HWND:", field.handle, target,
          win32gui.WindowFromPoint(target), focused_handle(), flush=True)
    keys_input.send_keys("goose", vk_packet=False)
    original_text = read_native_editor(field.handle)
    print("Before clicking editor:", repr(original_text), window_description(focused_handle()), flush=True)
    if original_text:
        keys_input.send_keys("^a{BACKSPACE}")
    print("Hit before clicking editor:", window_description(win32gui.WindowFromPoint(target)), flush=True)
    mouse.click(coords=target)
    for i in range(6):
        print("Postclick", i, window_description(focused_handle()), repr(read_native_editor(field.handle)), flush=True)
        time.sleep(.075)
    keys_input.send_keys("goose", vk_packet=False)
    assert wait_for(lambda: read_native_editor(field.handle) == "goose", 3), (
        "The text field did not receive keystrokes", read_native_editor(field.handle), window_description(focused_handle()))
    pane = Desktop(backend="uia").window(handle=handle)
    key = control(pane, "A")
    assert key, "Missing the A key on the chat keyboard"
    key.click_input()
    assert wait_for(lambda: read_native_editor(field.handle) == "goosea", 4), (
        "The virtual key did not reach the field", read_native_editor(field.handle), focused_handle())
    assert win32gui.GetForegroundWindow() == chat.handle and keyboard_handle(), "The virtual keyboard took focus"
    print("A real click opened the goose editor. Physical and virtual keystrokes both reached it.", flush=True)
    ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-keyboard.png")
    control(chat, "Close").click_input()
    assert wait_for(lambda: not bubble(), 5), "Close did not dismiss the chat"
    assert wait_for(lambda: not keyboard_handle(), 5), "The chat keyboard stayed open"
    expect_closed("closing the Goose bubble")
    print("Real mouse click opened the stock Goose bubble, Type Question opened the keyboard and X closed both.", flush=True)

    keys_input.send_keys("^%g")
    chat = wait_for(bubble, 8)
    assert chat
    time.sleep(.25)
    keys_input.send_keys("{ESC}")
    assert wait_for(lambda: not bubble(), 5), "Escape did not close the bubble"
    keys_input.send_keys("^%g")
    chat = wait_for(bubble, 8)
    assert chat
    time.sleep(.25)
    control(chat, "Circle Screen").click_input()
    assert wait_for(lambda: not bubble(), 5), "Circle Screen left the bubble open"
    overlay = wait_for(lambda: next((w for w in Desktop(backend="uia").windows(process=app.pid)
                                     if control(w, "Use selection")), None), 8)
    assert overlay, "Circle Screen did not open the selection overlay"
    keys_input.send_keys("{ESC}")
    assert wait_for(lambda: not win32gui.IsWindowVisible(overlay.handle), 5)
    print("Escape dismissed the bubble and Circle Screen opened the selection overlay.", flush=True)


def verify_slideshow(settings):
    instance = win32api.GetModuleHandle(None)
    klass = win32gui.WNDCLASS()
    klass.hInstance = instance
    klass.lpszClassName = "screenClass"
    klass.lpfnWndProc = win32gui.DefWindowProc
    klass.hbrBackground = win32gui.CreateSolidBrush(win32api.RGB(26, 34, 45))
    atom = win32gui.RegisterClass(klass)
    try:
        display = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0)))["Monitor"]
        handle = win32gui.CreateWindow(atom, "QA simulated PowerPoint slideshow", win32con.WS_POPUP,
                                       0, 0, display[2], display[3], 0, 0, instance, None)
        try:
            win32gui.SetWindowPos(handle, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            win32gui.UpdateWindow(handle)
            nest = wait_for(lambda: win32gui.FindWindow(None, "Goose Nest"), 7)
            assert nest and win32gui.IsWindowVisible(nest)
            assert wait_for(lambda: control(settings, "Desktop Goose is resting in its PowerPoint nest."), 17)
            ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-slideshow.png")
        finally:
            win32gui.DestroyWindow(handle)
        assert wait_for(lambda: not win32gui.IsWindowVisible(nest), 5)
        assert wait_for(lambda: control(settings, "Desktop Goose is visible on the primary display."), 5)
        assert not control(settings, "Desktop Goose preview is active for 30 seconds."), "Stale preview resumed"
        print("Simulated slideshow opened the nest, ended with the nest dismissed and restored normal schedule behavior.", flush=True)
    finally:
        win32gui.UnregisterClass("screenClass", instance)


def run(exe):
    app = subprocess.Popen([str(exe)], cwd=exe.parent)
    try:
        window = wait_for(lambda: current_app(app.pid), 30)
        prompt = wait_for(lambda: next((w for w in Desktop(backend="uia").windows()
                                        if w.window_text() == "Mod Enabler Warning"), None), 40)
        assert window and prompt, "EveTech or the desktop goose prompt did not start"
        control(prompt, "Yes").click_input()
        stock = next(p for p in psutil.Process(app.pid).children() if p.name().lower() == "goosedesktop.exe")
        assert hashlib.sha256(Path(stock.exe()).read_bytes()).hexdigest() == stock_exe_sha
        window.set_focus()
        window.maximize()
        control(window, "设置").click_input()
        window.set_focus()
        assert wait_for(lambda: control(window, "Desktop Goose is paused. Clear Pause Desktop Goose in the tray.")
                        or control(window, "Outside the school schedule. Use Preview Goose to see it for 30 seconds.")
                        or control(window, "Desktop Goose is visible on the primary display."), 15), "Goose Mod not ready"
        # Keep the host in view. Find orange beak pixels only against a frame without the pet.
        goose = win32gui.FindWindow(None, "EveTech · Desktop Goose")
        win32gui.ShowWindow(goose, win32con.SW_HIDE)
        preview = scroll_to_button(window, "预览桌鹅")
        preview.set_focus()
        expect_closed("focusing the Preview button before clicking the goose")
        time.sleep(.25)
        before = ImageGrab.grab(include_layered_windows=True).convert("RGB")
        win32gui.ShowWindow(goose, win32con.SW_SHOWNOACTIVATE)
        preview.click_input()
        assert wait_for(lambda: control(window, "Desktop Goose preview is active for 30 seconds."), 7)
        failures = []
        try:
            verify_bubble(app, before)
        except Exception as error:
            failures.append(str(error))
            print("Bubble verification:", type(error).__name__, str(error), flush=True)
            ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-keyboard-failed.png")
            chat = bubble()
            if chat:
                control(chat, "Close").click_input()
                if wait_for(lambda: not bubble(), 5):
                    print("The close button still dismissed the bubble.", flush=True)
        assert not failures, failures
        window.set_focus()
        verify_slideshow(window)
        control(window, "启用桌鹅").toggle()
        control(window, "保存设置").invoke()
        assert wait_for(lambda: not win32gui.FindWindow(None, "EveTech · Desktop Goose"), 8)
        assert not bubble()
        print("Disabling Desktop Goose stopped the stock process while the keyboard feature stayed enabled.", flush=True)
        assert not failures, failures
    except Exception:
        foreground = win32gui.GetForegroundWindow()
        print("QA foreground:", foreground, win32gui.GetWindowText(foreground), flush=True)
        print("QA GUI focus:", focused_handle(), flush=True)
        print("QA app processes:", [(p.pid, p.name()) for p in psutil.Process(app.pid).children(recursive=True)][:30], flush=True)
        bridge_log = Path(tempfile.gettempdir()) / "evetech-keyboard-bridge.log"
        if bridge_log.is_file():
            print(bridge_log.read_text(encoding="utf-8-sig", errors="replace"), flush=True)
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-failed.png")
        raise
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(5)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
