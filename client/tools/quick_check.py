"""Run the local release gate: offline UI tests and optional EXE smoke test."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ["appearance", "monitor", "ai", "updates"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, help="Also check this packaged EveTech.exe")
    args = parser.parse_args()
    started = monotonic()
    # Reserve time for interpreter startup and process cleanup.
    deadline = started + 18
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}

    def run(command, cwd):
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(command, 18)
        subprocess.run(command, cwd=cwd, env=env, timeout=remaining, check=True)

    try:
        run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_settings_layout.py"], ROOT)
        if args.exe:
            exe = args.exe.resolve(strict=True)
            with tempfile.TemporaryDirectory(prefix="evetech-quick-") as temp:
                report = Path(temp) / "smoke.json"
                env["EVETECH_DATA_DIR"] = str(Path(temp) / "data")
                run([str(exe), "--quick-smoke-test", str(report)], exe.parent)
                result = json.loads(report.read_text(encoding="utf-8"))
                sys.path.insert(0, str(ROOT))
                from evetech import VERSION
                if result != {"version": VERSION, "window": True, "sections": SECTIONS}:
                    raise ValueError(f"Unexpected application smoke result: {result!r}")
            print("Packaged startup and settings sections: OK")
    except subprocess.TimeoutExpired:
        print("Quick check timed out; build is not verified.", file=sys.stderr)
        return 1
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Quick check failed: {error}", file=sys.stderr)
        return 1
    print(f"Quick check passed in {monotonic() - started:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
