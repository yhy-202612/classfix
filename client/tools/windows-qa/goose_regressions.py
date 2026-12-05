"""Exercise real clicks on stock Goose, the x64 keyboard bridge and slideshow transitions."""
import ctypes
from ctypes import wintypes
import hashlib
import json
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
from test_ollama import TEXT, TEXT_REPLY, ollama_fixture
from evetech.storage import Store, data_directory

CHAT = "EveTech · Ask Goose"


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


def visible_nest():
    handle = win32gui.FindWindow(None, "Goose Nest")
    return handle if handle and win32gui.IsWindowVisible(handle) else 0


def windows_do_not_overlap(first, second):
    a = win32gui.GetWindowRect(first)
    b = win32gui.GetWindowRect(second)
    return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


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
    field = chat.child_window(control_type="Edit", title="Question").wrapper_object()
    assert wait_for(lambda: focused_handle() == field.handle, 3), window_description(focused_handle())
    keys_input.send_keys("goose", vk_packet=False)
    assert wait_for(lambda: read_native_editor(field.handle) == "goose", 3), (
        "The text field did not receive keystrokes", read_native_editor(field.handle), window_description(focused_handle()))
    print("Typing with the physical keyboard reached the Goose editor.", flush=True)
    ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-input.png")
    keyboard = wait_for(visible_keyboard, 12)
    assert keyboard, ("The chat keyboard did not open", window_description(focused_handle()))
    kind, handle = keyboard
    print("Detected chat keyboard:", kind, window_description(handle), flush=True)
    assert wait_for(lambda: windows_do_not_overlap(chat.handle, handle), 5), (
        win32gui.GetWindowRect(chat.handle), win32gui.GetWindowRect(handle))
    point = field.rectangle().mid_point()
    target = (point.x, point.y)
    mouse.click(coords=target)
    assert wait_for(lambda: focused_handle() == field.handle, 3), window_description(focused_handle())
    pane = Desktop(backend="uia").window(handle=handle)
    key = next((item for item in pane.descendants(control_type="Button")
                if item.element_info.name.lower() == "a"), None)
    assert key, "Missing the A key on the chat keyboard"
    key.click_input()
    assert wait_for(lambda: read_native_editor(field.handle).lower() == "goosea", 4), (
        "The virtual key did not reach the field", read_native_editor(field.handle), window_description(focused_handle()))
    assert win32gui.GetForegroundWindow() == chat.handle and visible_keyboard(), "The virtual keyboard took focus"
    print("A real click opened the goose editor. Physical and virtual keystrokes both reached it.", flush=True)
    ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-keyboard.png")
    control(chat, "Close").click_input()
    assert wait_for(lambda: not bubble(), 5), "Close did not dismiss the chat"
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
    verify_capture_overlay(app, "Use selection")
    print("Escape dismissed the bubble and Circle Screen opened the selection overlay.", flush=True)


def verify_capture_overlay(app, selection_label):
    overlay = wait_for(lambda: next((w for w in Desktop(backend="uia").windows(process=app.pid)
                                     if control(w, selection_label)), None), 8)
    assert overlay, "The capture selection overlay did not open"
    assert wait_for(lambda: win32gui.GetForegroundWindow() == overlay.handle, 3)
    get_property = ctypes.windll.user32.GetPropW
    get_property.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    get_property.restype = wintypes.HANDLE
    assert get_property(overlay.handle, "EveTech.CaptureOverlay"), "The capture overlay is missing its native marker"
    for _ in range(10):
        assert win32gui.GetForegroundWindow() == overlay.handle
        assert not visible_nest(), "The capture overlay triggered the Goose nest"
        time.sleep(.12)
    keys_input.send_keys("{ESC}")
    assert wait_for(lambda: not win32gui.IsWindowVisible(overlay.handle), 5)
    print(f"The {selection_label} overlay stayed in front without opening the Goose nest.", flush=True)


def verify_powerpoint_nest(settings):
    instance = win32api.GetModuleHandle(None)
    klass = win32gui.WNDCLASS()
    klass.hInstance = instance
    klass.lpszClassName = "screenClass"
    klass.lpfnWndProc = win32gui.DefWindowProc
    klass.hbrBackground = win32gui.CreateSolidBrush(win32api.RGB(26, 34, 45))
    atom = win32gui.RegisterClass(klass)
    try:
        display = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0)))["Monitor"]
        handle = win32gui.CreateWindow(atom, "QA full-screen window", win32con.WS_POPUP,
                                       display[0], display[1], display[2] - display[0], display[3] - display[1],
                                       0, 0, instance, None)
        try:
            win32gui.SetWindowPos(handle, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            win32gui.UpdateWindow(handle)
            nest = wait_for(visible_nest, 7)
            assert nest, "PowerPoint slideshow did not show the nest"
            assert wait_for(lambda: control(settings, "Desktop Goose is resting in its PowerPoint nest."), 17)
            left, top, right, bottom = win32gui.GetWindowRect(nest)
            assert display[0] <= left < right <= display[2] and display[1] <= top < bottom <= display[3]
            ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-slideshow.png")
        finally:
            win32gui.DestroyWindow(handle)
        assert wait_for(lambda: not win32gui.IsWindowVisible(nest), 5)
        assert wait_for(lambda: control(settings, "Desktop Goose is visible on the primary display."), 5)
        assert not control(settings, "Desktop Goose preview is active for 30 seconds."), "Stale preview resumed"
        print("The PowerPoint window opened the nest on its display. Exit restored normal schedule behavior.", flush=True)
    finally:
        win32gui.UnregisterClass(klass.lpszClassName, instance)


def verify_fullscreen_player(settings):
    title = "EveTech QA full-screen player"
    source = f"""from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication([])
window = QWidget(None, Qt.WindowType.FramelessWindowHint)
window.setWindowTitle({title!r})
window.setStyleSheet('background: #243446')
window.showFullScreen()
window.raise_()
window.activateWindow()
app.exec()
"""
    fixture = subprocess.Popen([sys.executable, "-c", source])
    try:
        handle = wait_for(lambda: win32gui.FindWindow(None, title), 10)
        assert handle and win32gui.IsWindowVisible(handle), f"Player window failed to start ({fixture.poll()})"
        player = Desktop(backend="win32").window(handle=handle)
        player.set_focus()
        assert wait_for(lambda: win32gui.GetForegroundWindow() == handle, 4), window_description(win32gui.GetForegroundWindow())
        print("Active full-screen fixture:", window_description(handle), flush=True)
        nest = wait_for(visible_nest, 7)
        assert nest, "The active full-screen player did not show the nest"
        assert wait_for(lambda: control(settings, "Desktop Goose is resting in its full-screen nest."), 17)
        display = win32api.GetMonitorInfo(win32api.MonitorFromWindow(handle))["Monitor"]
        left, top, right, bottom = win32gui.GetWindowRect(nest)
        assert display[0] <= left < right <= display[2] and display[1] <= top < bottom <= display[3]
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-fullscreen.png")
    except Exception:
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-goose-fullscreen-failed.png")
        raise
    finally:
        fixture.terminate()
        fixture.wait(5)
    assert wait_for(lambda: not win32gui.IsWindowVisible(nest), 5)
    assert wait_for(lambda: control(settings, "Desktop Goose is visible on the primary display."), 5)
    print("An ordinary full-screen window opened the nest on its display. Exit restored normal schedule behavior.", flush=True)


def verify_wander_pause(app, goose):
    win32gui.ShowWindow(goose, win32con.SW_HIDE)
    time.sleep(.25)
    baseline = ImageGrab.grab(include_layered_windows=True).convert("RGB")
    win32gui.ShowWindow(goose, win32con.SW_SHOWNOACTIVATE)
    anchor = None
    pause_start = 0
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        frame = visible_goose(app.pid, baseline)
        if frame:
            point = frame[2]
            now = time.monotonic()
            if anchor is None:
                anchor, pause_start = point, now
            elif max(abs(point[0] - anchor[0]), abs(point[1] - anchor[1])) > 12:
                duration = now - pause_start
                if 3.4 < duration < 9:
                    print(f"Stock Goose held its position for {duration:.1f}s, then resumed walking.", flush=True)
                    return
                anchor, pause_start = point, now
        time.sleep(.12)
    raise AssertionError("Did not observe the longer wandering pause followed by walking")


def verify_chat_history(server):
    questions = ("My goose is called Maple.", "What did I name my goose?")
    history = data_directory() / "goose-chat.jsonl"

    def saved_turns():
        if not history.is_file():
            return []
        return [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines() if line]

    for index, question in enumerate(questions, 1):
        keys_input.send_keys("^%g")
        chat = wait_for(bubble, 8)
        assert chat, "The goose chat did not reopen for a follow-up"
        time.sleep(.25)
        control(chat, "Type Question").click_input()
        field = chat.child_window(control_type="Edit", title="Question").wrapper_object()
        field.set_edit_text(question)
        control(chat, "Send").click_input()
        assert wait_for(lambda: len(saved_turns()) == index, 12), "The answer was not written to the chat history"
        if bubble():
            control(chat, "Close").click_input()
        assert wait_for(lambda: not bubble(), 5)
        expect_closed("leaving the Goose editor")
    assert saved_turns() == [{"question": q, "answer": TEXT_REPLY} for q in questions]
    requests = [body for path, _, body in server.requests if path == "/api/chat"]
    assert len(requests) == 2 and "You are a goose" in requests[1]["messages"][0]["content"], requests
    assert requests[1]["messages"][1:] == [
        {"role": "user", "content": questions[0]}, {"role": "assistant", "content": TEXT_REPLY},
        {"role": "user", "content": questions[1]},
    ], requests
    print("Reopening the Goose chat sent the previous question and answer with the follow-up.", flush=True)


def run(exe, server):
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
        window.set_focus()
        control(window, "截图问 AI").click_input()
        verify_capture_overlay(app, "使用此区域")
        verify_powerpoint_nest(window)
        verify_fullscreen_player(window)
        window.set_focus()
        verify_wander_pause(app, goose)
        verify_chat_history(server)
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
    with ollama_fixture() as (url, server):
        Store(data_directory()).update_settings({"ollama_url": url, "ollama_model": TEXT})
        run(Path(sys.argv[1]).resolve(), server)
