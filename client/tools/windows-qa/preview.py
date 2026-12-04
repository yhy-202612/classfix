"""Exercise the packaged application on an interactive Windows desktop."""
import ctypes
import hashlib
from ctypes import wintypes
from pathlib import Path
import os
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from PIL import ImageChops, ImageGrab
import psutil
import win32api
import win32con
import win32gui
from pywinauto import Desktop, keyboard, mouse
from pywinauto.uia_defines import NoPatternInterfaceError

client_root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(client_root), str(client_root / "tests")]
from evetech.storage import Store, data_directory
from test_ollama import IMAGE_REPLY, TEXT_REPLY, VISION, ollama_fixture


user = ctypes.WinDLL("user32", use_last_error=True)
callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user.EnumWindows.argtypes = (callback, wintypes.LPARAM)
user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user.IsWindowVisible.argtypes = (wintypes.HWND,)
user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user.SystemParametersInfoW.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT)
user.SetProcessDPIAware()
dwm = ctypes.WinDLL("dwmapi")
dwm.DwmGetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.RECT), wintypes.DWORD)
report = Path(os.environ["QA_REPORT"])
report.mkdir(parents=True, exist_ok=True)
stock_exe_sha = "943fd1ea44266c5d7fa02f2b292db095a4e6ba8027a1f6c73fd60d1165e63aff"
notepad_title = 'Goose "Not-epad"'


def wait_for(read, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = read()
        if value:
            return value
        time.sleep(0.25)
    return None


def current_app(pid):
    return next((w for w in Desktop(backend="uia").windows(process=pid)
                 if w.window_text().startswith("EveTech") and w.is_visible()), None)


def control(window, label):
    return next((w for w in window.descendants() if w.window_text() == label), None)


def scroll_to_button(window, name):
    bounds = window.rectangle()
    middle = bounds.top + (bounds.bottom - bounds.top) * 3 // 4
    for _ in range(20):
        item = control(window, name)
        if item and item.is_visible() and bounds.top + 100 < item.rectangle().mid_point().y < middle:
            return item
        mouse.scroll(coords=(bounds.right - 135, middle), wheel_dist=-2)
        time.sleep(.2)
    raise RuntimeError(f"Could not scroll to {name}")


def desktop_pet_status(window):
    return [w.window_text() for w in window.descendants(control_type="Text") if any(
        text in w.window_text().lower() for text in ("preview", "goose", "pet helper"))]


def pet_bounds(pid):
    children = {
        child.pid for child in psutil.Process(pid).children()
        if child.name().casefold() == "goosedesktop.exe"
    }
    positions = []

    @callback
    def collect(hwnd, lparam):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in children and user.IsWindowVisible(hwnd):
            rect = wintypes.RECT()
            if user.GetWindowRect(hwnd, ctypes.byref(rect)):
                if rect.right - rect.left > 500 and rect.bottom - rect.top > 400:
                    positions.append((rect.left, rect.top, rect.right, rect.bottom))
        return True

    user.EnumWindows(collect, 0)
    return positions


def is_above(window, other):
    while other:
        other = win32gui.GetWindow(other, win32con.GW_HWNDPREV)
        if other == window:
            return True
    return False


def orange_over_note(screenshot, note, from_right):
    left, top, right, bottom = note
    edge = left if from_right else right
    middle = (top + bottom) // 2
    strip = screenshot.crop((edge - (0 if from_right else 9), middle - 10,
                             edge + (9 if from_right else 0), middle + 10)).convert("RGB")
    return sum(r >= 240 and 135 <= g <= 190 and b <= 50 for r, g, b in strip.getdata())


def visible_note_frame(note):
    frame = wintypes.RECT()
    # Extended frame bounds exclude the invisible DWM margins in GetWindowRect.
    if dwm.DwmGetWindowAttribute(note, 9, ctypes.byref(frame), ctypes.sizeof(frame)) == 0:
        return frame.left, frame.top, frame.right, frame.bottom
    return win32gui.GetWindowRect(note)


def check_stock_delivery():
    original = Path(os.environ["EVETECH_DATA_DIR"]) / "desktop-goose" / "v0.31"
    assert hashlib.sha256((original / "GooseDesktop.exe").read_bytes()).hexdigest() == stock_exe_sha
    with TemporaryDirectory() as tmp:
        folder = copytree(original, Path(tmp) / "stock")
        # Accelerate idle between pranks and keep the cursor and audio undisturbed.
        (folder / "config.ini").write_text(
            "Version_DoNotEdit=1\nEnableMods=False\nSilenceSounds=True\n"
            "Task_CanAttackMouse=False\nAttackRandomly=False\n"
            "FirstWanderTimeSeconds=0.5\nMinWanderingTimeSeconds=0.5\nMaxWanderingTimeSeconds=0.8\n",
            encoding="ascii",
        )
        process = subprocess.Popen([str(folder / "GooseDesktop.exe")], cwd=folder)
        try:
            goose = wait_for(lambda: next((hwnd for hwnd in stock_windows(process.pid)
                                          if win32gui.GetWindowRect(hwnd)[2] > 500), None), 8)
            assert goose, "Stock Desktop Goose did not start"
            assert win32gui.GetWindowLong(goose, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST
            display_left, _, display_right, _ = win32gui.GetWindowRect(goose)
            for _ in range(4):
                side = None
                blocked = None
                clear = None
                deadline = time.monotonic() + 25
                previous = None
                move_start = None
                while time.monotonic() < deadline:
                    note = win32gui.FindWindow(None, notepad_title)
                    for popup in stock_windows(process.pid):
                        if popup not in (goose, note):
                            user.PostMessageW(popup, win32con.WM_CLOSE, 0, 0)
                    if note and win32gui.IsWindowVisible(note):
                        rect = win32gui.GetWindowRect(note)
                        left, _, right, _ = rect
                        note_topmost = win32gui.GetWindowLong(note, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST
                        if note_topmost and previous != rect:
                            if left < display_left:
                                side = False
                            if right > display_right:
                                side = True
                            visible_width = min(right, display_right) - max(left, display_left)
                            if side is not None and visible_width >= 95:
                                above = is_above(goose, note)
                                desktop = ImageGrab.grab(include_layered_windows=True)
                                orange = orange_over_note(desktop, visible_note_frame(note), side)
                                frame = (desktop, rect, orange)
                                move_start = move_start or time.monotonic()
                                if above:
                                    clear = frame
                                elif blocked is None or orange < blocked[2]:
                                    blocked = frame
                                if blocked and time.monotonic() - move_start >= 0.35:
                                    break
                        previous = rect
                    time.sleep(0.025)
                chosen = blocked or clear
                if chosen:
                    chosen[0].save(report / "preview-stock-drag.png")
                    print(f"Stock v0.31, both windows topmost. Note above goose: {blocked is not None}. "
                          f"Note bounds: {chosen[1]}. Orange beak pixels crossing note edge: {chosen[2]}.",
                          flush=True)
                    return
            raise RuntimeError("Could not capture the unmodified goose dragging a stock Not-epad")
        finally:
            process.terminate()
            process.wait(timeout=10)


def stock_windows(pid):
    windows = []

    @callback
    def collect(hwnd, lparam):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            windows.append(hwnd)
        return True

    user.EnumWindows(collect, 0)
    return windows


def visible_goose(pid, before):
    screen = ImageGrab.grab(include_layered_windows=True).convert("RGB")
    for box in pet_bounds(pid):
        crop = screen.crop(box)
        red, green, blue = crop.split()
        changed = ImageChops.difference(before.crop(box), crop).convert("L").point(lambda v: 255 if v else 0)
        white = ImageChops.multiply(changed, ImageChops.darker(ImageChops.darker(red, green), blue).point(
            lambda v: 255 if v == 255 else 0))
        body = white.getbbox()
        if not body:
            continue
        left, top, right, bottom = body
        if right - left > 105 or bottom - top > 75 or white.histogram()[255] < 45:
            continue
        origin = (max(0, left - 12), max(0, top - 8))
        orange_mask = ImageChops.multiply(red.point(lambda v: 255 if v == 255 else 0),
                                          green.point(lambda v: 255 if v == 165 else 0))
        orange_mask = ImageChops.multiply(orange_mask, blue.point(lambda v: 255 if v == 0 else 0))
        padded = (*origin, min(crop.width, right + 12), min(crop.height, bottom + 16))
        orange = ImageChops.multiply(orange_mask, changed).crop(padded)
        beak = orange.getbbox()
        if beak and orange.histogram()[255] >= 8:
            x = next(x for x in range(beak[0], beak[2]) if orange.getpixel((x, beak[1])))
            return screen, (box[0] + padded[0], box[1] + padded[1], box[0] + padded[2], box[1] + padded[3]), (
                box[0] + origin[0] + x, box[1] + origin[1] + beak[1] + 2)
    return None


def check_nest(window):
    name = "screenClass"
    instance = win32api.GetModuleHandle(None)
    brush = win32gui.CreateSolidBrush(win32api.RGB(28, 28, 28))
    klass = win32gui.WNDCLASS()
    klass.hInstance = instance
    klass.lpszClassName = name
    klass.lpfnWndProc = win32gui.DefWindowProc
    klass.hbrBackground = brush
    atom = win32gui.RegisterClass(klass)
    hwnd = win32gui.CreateWindow(atom, "Test slideshow window", win32con.WS_POPUP, 0, 0, 1024, 768,
                                 0, 0, instance, None)
    try:
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                             win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                             win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
        win32gui.UpdateWindow(hwnd)
        nest = wait_for(lambda: win32gui.FindWindow(None, "Goose Nest"), 5)
        assert nest and win32gui.GetForegroundWindow() != nest, "The nest took focus from the slideshow"
        check_nest_activity(window, nest)
    except Exception:
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-nest-failure.png")
        print(f"Desktop Pet status during slideshow: {desktop_pet_status(window)}", flush=True)
        raise
    finally:
        win32gui.DestroyWindow(hwnd)
        win32gui.UnregisterClass(name, instance)
    assert wait_for(lambda: not win32gui.IsWindowVisible(nest), 5), "The nest did not hide after the slideshow"


def nest_frame(nest):
    screen = ImageGrab.grab(include_layered_windows=True).convert("RGB")
    bounds = win32gui.GetWindowRect(nest)
    art = screen.crop(bounds)
    upper = art.crop((24, 8, art.width - 24, 74)).convert("L")
    glow = upper.point(lambda value: 255 if value == 255 else 0)
    goose = glow.getbbox() if 110 <= glow.histogram()[255] < 1800 else None
    return screen, art, bounds, goose


def drag_nest(bounds, dx, dy):
    x, y = bounds[0] + 86, bounds[1] + 99
    mouse.press(coords=(x, y))
    mouse.move(coords=(x + dx, y + dy))
    mouse.release(coords=(x + dx, y + dy))


def check_nest_activity(window, nest):
    def status(phrase):
        return any(phrase in text for text in desktop_pet_status(window))

    assert wait_for(lambda: status("resting in its"), 14), "The goose did not settle into its nest"
    screen, art, start, sleeper = nest_frame(nest)
    assert sleeper, "The resting goose was not visible"
    screen.save(report / "preview-nest.png")
    art.save(report / "preview-nest-detail.png")
    colors = art.getcolors(24000)
    foliage = sum(count for count, (r, g, b) in colors if g > r + 8 and g > b + 20)
    grain = {(r, g, b) for count, (r, g, b) in colors
             if count >= 3 and r > g + 25 and 45 < b < 160 and g > b + 20}
    assert foliage > 35 and len(grain) > 20, "The nest did not show leaves and straw texture"
    beak_or_feet = [(x, y) for y in range(8, 99) for x in range(25, art.width - 25)
                    if art.getpixel((x, y)) == (255, 165, 0)]
    xs, ys = zip(*beak_or_feet)
    assert max(xs) - min(xs) < 15 and max(ys) - min(ys) < 15, "Feet were visible beside the beak"
    print("The resting goose has leaves, straw and a visible beak with its feet tucked.", flush=True)

    drag_nest(start, -185, -58)
    _, _, moved, after = nest_frame(nest)
    assert moved[0] == start[0] - 185 and moved[1] == start[1] - 58, (start, moved)
    assert after == sleeper and status("resting in its"), "Dragging did not preserve the resting goose's pose"
    assert win32gui.GetForegroundWindow() != nest, "Dragging the nest took focus"
    print("The resting goose stayed in the nest while it was dragged.", flush=True)

    screen, _, moved, _ = nest_frame(nest)
    screen.save(report / "preview-nest-dragged.png")
    x = moved[0] + 24 + (sleeper[0] + sleeper[2]) // 2
    y = moved[1] + 8 + (sleeper[1] + sleeper[3]) // 2
    win32api.SetCursorPos((x, y))
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    frames = [screen.resize((768, 576))]
    observed = set()
    wake_start = time.monotonic()
    while time.monotonic() - wake_start < 1.25:
        screen, _, _, guest = nest_frame(nest)
        if guest:
            observed.add(guest[1])
        frames.append(screen.resize((768, 576)))
        time.sleep(.023)
    assert wait_for(lambda: status("awake by its"), 3), "Clicking the resting goose did not wake it"
    assert observed and min(observed) <= sleeper[1] - 5, (sleeper, observed)
    assert win32gui.GetForegroundWindow() != nest, "Waking the goose took focus"
    frames[0].save(report / "preview-nest-wake.gif", save_all=True, append_images=frames[1:],
                   duration=75, loop=0, optimize=True)

    time.sleep(max(0, 4 - (time.monotonic() - wake_start)))
    drag_nest(moved, -238, -82)
    reset = time.monotonic()
    new_home = win32gui.GetWindowRect(nest)
    assert new_home[0] == moved[0] - 238 and new_home[1] == moved[1] - 82, (moved, new_home)
    assert status("awake by its"), "Dragging the empty nest ended its awake period"
    while time.monotonic() - reset < 28:
        time.sleep(min(1, max(0, 28 - (time.monotonic() - reset))))
        assert status("awake by its"), "The goose returned before the idle period finished"
    assert wait_for(lambda: status("walking to its"), 7), "The goose did not look for its nest after 30 seconds"
    wake_seconds = time.monotonic() - reset
    assert 29.25 <= wake_seconds <= 34, f"The goose waited {wake_seconds:.2f} seconds"
    assert wait_for(lambda: status("resting in its"), 14), "The goose did not return to the relocated nest"
    screen, _, home, returned = nest_frame(nest)
    assert home == new_home and returned, (home, new_home)
    screen.save(report / "preview-nest-returned.png")
    print(f"Goose tucked its feet, moved with the nest, rose by {sleeper[1] - min(observed)} px, "
          f"and walked back to the relocated nest after {wake_seconds:.2f} idle seconds.", flush=True)


def check_text_delivery(window, preview, child_pid):
    window.set_focus()
    preview.click_input()
    time.sleep(0.75)
    keyboard.send_keys("^%g")
    bubble = wait_for(lambda: next((item for item in Desktop(backend="uia").windows()
                                   if item.window_text() == "EveTech · Ask Goose" and item.is_visible()), None))
    assert bubble is not None, "Text chat did not open"
    control(bubble, "Type Question").click_input()
    time.sleep(0.4)
    editor = next(item for item in bubble.descendants(control_type="Edit") if item.element_info.name == "Question")
    editor.set_edit_text("Why does 2x + 6 = 14 become 2x = 8?")
    ImageGrab.grab(include_layered_windows=True).save(report / "preview-text-question.png")
    note_title = notepad_title + " · Answer"
    assert not win32gui.FindWindow(None, note_title), "A note appeared before sending a question"
    control(bubble, "Send").click_input()

    display = pet_bounds(child_pid)[0]
    goose = win32gui.FindWindow(None, "EveTech · Desktop Goose")
    assert goose, "The original goose window was missing"
    entering = None
    settled = None
    from_right = None
    best_beak = 0
    frames = []
    start = time.monotonic()
    while time.monotonic() - start < 30:
        note = win32gui.FindWindow(None, note_title)
        if note and win32gui.IsWindowVisible(note):
            left, top, right, bottom = win32gui.GetWindowRect(note)
            effective_width = min(display[2], right) - max(display[0], left)
            if effective_width > 0:
                screenshot = ImageGrab.grab(include_layered_windows=True)
                frames.append(screenshot.resize((768, 576)))
                if win32gui.GetWindowLong(note, win32con.GWL_EXSTYLE) & 0x08000000:
                    assert is_above(goose, note), "Not-epad covered the goose while dragging"
                    assert win32gui.GetForegroundWindow() != note, "Delivering the note took keyboard focus"
                    if from_right is not None and effective_width >= 105:
                        orange = orange_over_note(screenshot, visible_note_frame(note), from_right)
                        if orange > best_beak:
                            best_beak = orange
                            screenshot.save(report / "preview-notepad-drag.png")
                if entering is None and 45 < effective_width < right - left - 45:
                    entering = (left, top, right, bottom)
                    from_right = right > display[2]
                if not win32gui.GetWindowLong(note, win32con.GWL_EXSTYLE) & 0x08000000:
                    if effective_width == right - left:
                        settled = (left, top, right, bottom)
                        screenshot.save(report / "preview-notepad-delivered.png")
                        break
        time.sleep(0.12)

    assert entering is not None, "Did not see a Not-epad window crossing the display edge"
    assert settled is not None, "The original Not-epad did not finish delivery inside the display"
    assert abs(entering[0] - settled[0]) > 45, "The note did not move from its entry point"
    assert best_beak >= 4, "The orange beak was not visible across the edge of the note"
    reply = Desktop(backend="uia").window(handle=note).descendants(control_type="Edit")[0]
    assert reply.get_value() == TEXT_REPLY, "The note did not contain the local Ollama answer"
    frames[0].save(report / "preview-notepad-walk.gif", save_all=True, append_images=frames[1:],
                   duration=140, loop=0, optimize=True)
    print(f"Original Not-epad crossed the edge {entering} and landed {settled} with the text answer.", flush=True)
    print(f"Goose stayed above the note while dragging; {best_beak} orange beak pixels overlap its edge.",
          flush=True)
    win32gui.PostMessage(note, win32con.WM_CLOSE, 0, 0)
    assert wait_for(lambda: not win32gui.IsWindow(note), 5), "The delivered note could not be closed"


def check_screen_answer(question):
    editor = next(item for item in question.descendants(control_type="Edit")
                  if item.element_info.name == "Question")
    editor.click_input()
    keyboard.send_keys("What is circled?", with_spaces=True)
    control(question, "Send screenshot").click_input()
    handle = wait_for(lambda: win32gui.FindWindow(None, "Confirm screenshot sharing"), 8)
    assert handle, "Screenshot confirmation did not open"
    confirm = Desktop(backend="uia").window(handle=handle).wrapper_object()
    assert any("Ollama on this computer" in item.window_text() for item in confirm.descendants())
    control(confirm, "Send").click_input()
    output = next(item for item in question.descendants(control_type="Edit")
                  if item.element_info.name == "AI answer")

    def read_answer():
        try:
            return output.iface_text.DocumentRange.GetText(-1)
        except NoPatternInterfaceError:
            return output.get_value()

    assert wait_for(lambda: IMAGE_REPLY in read_answer(), 10), "Circle Screen did not display the local answer"
    time.sleep(.22)
    ImageGrab.grab(include_layered_windows=True).save(report / "preview-ollama-circle-screen.png")


def check_packaged_app(exe, server, nest_only=False):
    child = subprocess.Popen([str(exe)], cwd=exe.parent)
    try:
        window = wait_for(lambda: current_app(child.pid), 30)
        if not window:
            raise RuntimeError("EveTech did not open an interactive window")
        prompt = wait_for(lambda: next(
            (w for w in Desktop(backend="uia").windows() if w.window_text() == "Mod Enabler Warning"), None))
        if not prompt:
            raise RuntimeError("Original Desktop Goose did not ask to enable its Mod")
        control(prompt, "Yes").click_input()
        original = next(p for p in psutil.Process(child.pid).children() if p.name().lower() == "goosedesktop.exe")
        assert hashlib.sha256(Path(original.exe()).read_bytes()).hexdigest() == stock_exe_sha
        window.set_focus()
        settings = wait_for(lambda: control(window, "\u8bbe\u7f6e"))
        if not settings:
            print("Window controls:", [w.window_text() for w in window.descendants()], flush=True)
            raise RuntimeError("Settings navigation was missing from Windows UI Automation")
        settings.click_input()
        scroll_to_button(window, "刷新模型").click_input()
        assert wait_for(lambda: any(path == "/api/tags" for path, _, _ in server.requests), 8), "Model list was not requested"
        assert wait_for(lambda: control(window, "请选择模型并保存 AI 设置。"), 8), "Model refresh did not complete"
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-ollama-settings.png")
        preview = scroll_to_button(window, "Preview Goose")
        ready = wait_for(lambda: [text for text in desktop_pet_status(window) if
                                   "outside the school schedule" in text.casefold() or "visible on the primary display" in text], 15)
        if not ready:
            raise RuntimeError(f"The helper did not start before the test: {desktop_pet_status(window)!r}")
        if nest_only:
            check_nest(window)
            window.set_focus()
            control(window, "Debug mode: ignore the school schedule").click_input()
            control(window, "Save Settings").click_input()
            check_text_delivery(window, preview, child.pid)
            chats = [body for path, _, body in server.requests if path == "/api/chat"]
            assert len(chats) == 1 and chats[0]["model"] == VISION
            print("The original Goose Not-epad still opens with the text reply.", flush=True)
            return
        check_stock_delivery()
        window.set_focus()
        time.sleep(2)
        before = ImageGrab.grab(include_layered_windows=True).convert("RGB")
        before.save(report / "preview-before.png")
        print("Before clicking:", desktop_pet_status(window), flush=True)
        preview.click_input()
        result = wait_for(lambda: visible_goose(child.pid, before), 12)
        status = wait_for(lambda: [text for text in desktop_pet_status(window) if "preview is active" in text],
                          2) or desktop_pet_status(window)
        print("After clicking:", status, "Goose window bounds:", pet_bounds(child.pid), flush=True)
        if not result:
            raise RuntimeError("No rendered goose was visible in the captured Windows desktop pixels")
        screen, box, beak = result
        screen.save(report / "preview-windows.png")
        screen.crop(box).save(report / "preview-goose-detail.png")
        print("Visible native goose:", box, flush=True)
        if not any("preview is active" in message for message in status):
            raise RuntimeError("EveTech did not acknowledge the preview")
        def click_goose():
            frame = visible_goose(child.pid, before)
            if frame:
                mouse.move(coords=frame[2])
                time.sleep(.08)
                mouse.click(coords=frame[2])
            return next((w for w in Desktop(backend="uia").windows()
                         if w.window_text() == "EveTech · Ask Goose" and w.is_visible()), None)

        bubble = wait_for(click_goose, 8)
        if bubble is None:
            raise RuntimeError("Clicking the native goose did not open the chat bubble")
        time.sleep(.3)
        desktop = ImageGrab.grab(include_layered_windows=True)
        desktop.save(report / "preview-bubble.png")
        compact = win32gui.GetWindowRect(bubble.handle)
        choice = control(bubble, "Type Question").rectangle().mid_point()
        win32api.SetCursorPos((choice.x, choice.y))
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        frames = [desktop.resize((768, 576))]
        heights = set()
        for _ in range(12):
            left, top, right, bottom = win32gui.GetWindowRect(bubble.handle)
            heights.add(bottom - top)
            frames.append(ImageGrab.grab(include_layered_windows=True).resize((768, 576)))
            time.sleep(.012)
        time.sleep(.35)
        expanded = ImageGrab.grab(include_layered_windows=True)
        expanded.save(report / "preview-question.png")
        frames.extend([expanded.resize((768, 576))] * 10)
        _, top, _, bottom = win32gui.GetWindowRect(bubble.handle)
        compact_height = compact[3] - compact[1]
        assert bottom - top > compact_height + 100
        assert any(compact_height < height < bottom - top for height in heights), "The chat skipped the expansion"
        control(bubble, "Circle Screen").click_input()
        frames[0].save(report / "preview-bubble-expand.gif", save_all=True, append_images=frames[1:],
                       duration=35, loop=0, optimize=True)
        print(f"Goose chat expanded through window heights {sorted(heights)}.", flush=True)
        picker = wait_for(lambda: next((w for w in Desktop(backend="uia").windows(process=child.pid)
                                       if control(w, "Use selection")), None), 8)
        if picker is None:
            raise RuntimeError("Circle Screen did not open the capture overlay")
        mouse.move(coords=(300, 200))
        mouse.press(coords=(300, 200))
        mouse.move(coords=(580, 390))
        mouse.release(coords=(580, 390))
        use = control(picker, "Use selection")
        if not use.is_enabled():
            raise RuntimeError("Drawing a region did not enable confirmation")
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-selection.png")
        use.click_input()
        question = wait_for(lambda: next((w for w in Desktop(backend="uia").windows(process=child.pid)
                                         if w.window_text() == "EveTech · Circle Screen"), None), 8)
        if question is None:
            raise RuntimeError("The screenshot annotation window did not open")
        time.sleep(.2)
        canvas = control(question, "Screenshot annotation")
        area = canvas.rectangle()
        middle = area.mid_point()
        mouse.press(coords=(middle.x - 52, middle.y - 20))
        for dx, dy in [(-40, -35), (0, -39), (36, -28), (46, 7), (28, 30), (-13, 37), (-48, 22), (-52, -20)]:
            mouse.move(coords=(middle.x + dx, middle.y + dy))
        mouse.release(coords=(middle.x - 52, middle.y - 20))
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-annotation.png")
        check_screen_answer(question)
        control(question, "Close").click_input() if control(question, "Close") else question.close()
        check_nest(window)
        window.set_focus()
        preview.click_input()
        frames = []
        for _ in range(32):
            frames.append(ImageGrab.grab(include_layered_windows=True).resize((640, 480)))
            time.sleep(.12)
        frames[0].save(report / "preview-walk.gif", save_all=True, append_images=frames[1:],
                       duration=140, loop=0, optimize=True)
        control(window, "Debug mode: ignore the school schedule").click_input()
        control(window, "Save Settings").click_input()
        check_text_delivery(window, preview, child.pid)
        chats = [body for path, _, body in server.requests if path == "/api/chat"]
        assert len(chats) == 2 and all(body["model"] == VISION for body in chats)
        assert all(key is None for _, key, _ in server.requests), "A credential reached the local server"
        image_message, text_message = [body["messages"][-1] for body in chats]
        assert image_message["images"] and "What is circled" in image_message["content"]
        assert "images" not in text_message and "2x + 6" in text_message["content"]
        print("Ollama model refresh, Circle Screen and the original Goose Not-epad passed on Windows.", flush=True)
    except Exception:
        ImageGrab.grab(include_layered_windows=True).save(report / "preview-failure.png")
        raise
    finally:
        process = psutil.Process(child.pid) if child.poll() is None else None
        if process:
            for helper in process.children(recursive=True):
                try:
                    helper.terminate()
                except psutil.NoSuchProcess:
                    pass
            child.terminate()


if __name__ == "__main__":
    effects = ctypes.c_int()
    assert user.SystemParametersInfoW(0x1042, 0, ctypes.byref(effects), 0)
    original_effects = effects.value
    try:
        if not original_effects:
            assert user.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1), 0)
        assert user.SystemParametersInfoW(0x1042, 0, ctypes.byref(effects), 0) and effects.value
        with ollama_fixture() as (url, server):
            Store(data_directory()).update_settings({"ai_provider": "ollama", "ollama_url": url, "ollama_model": VISION})
            check_packaged_app(Path(sys.argv[1]).resolve(), server, "--nest" in sys.argv[2:])
    finally:
        if not original_effects:
            user.SystemParametersInfoW(0x1043, 0, None, 0)
