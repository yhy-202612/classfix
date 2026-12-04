#!/usr/bin/env python3
"""Check the Windows keyboard helper's build and thread ownership."""
import os
from pathlib import Path

root = Path(os.environ.get("CF_CLIENT_DIR") or (Path(__file__).resolve().parents[1] / "client"))
goose = root / "desktop_goose"
source = goose / "src"
build = (goose / "build.ps1").read_text(encoding="utf-8")
install = (root / "evetech" / "goose_install.py").read_text(encoding="utf-8")
bridge = (source / "KeyboardBridge.cs").read_text(encoding="utf-8")
program = (source / "Program.cs").read_text(encoding="utf-8")
keyboard = (source / "TouchKeyboard.cs").read_text(encoding="utf-8")

assert "/platform:x64" in build and build.isascii()
assert "--keyboard" in bridge and "--keyboard" in program
assert 'root / "EveTechGoose.exe"' in install
assert "controls.SetApartmentState(ApartmentState.STA)" in keyboard
assert "FollowFocus(pane)" in keyboard
assert keyboard.count("pane.Update()") == 1
assert "keyboard.Bounds" in program and "keyboard.Update(" not in program
assert '"osk.exe"' in keyboard and "UseShellExecute = true" in keyboard
assert "taskkill" not in keyboard
print("Windows keyboard helper build and thread ownership checks passed.")
