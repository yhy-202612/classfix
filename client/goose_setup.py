"""Standalone Windows downloader for the Desktop Goose component of EveTech."""

import argparse
import sqlite3
import sys

from evetech.goose_install import GOOSE_PAGE, GooseInstallError, install_goose
from evetech.storage import Store, data_directory


def console_progress(stage, done, total):
    """Draw the standalone console downloader's progress on a single line."""
    width = 28
    if stage == "download" and total > 0:
        ratio = max(0.0, min(1.0, done / total))
        filled = int(round(ratio * width))
        sys.stdout.write("\r[%s%s] %3d%%  %.1f / %.1f MB" % (
            "#" * filled, "-" * (width - filled),
            min(100, done * 100 // total), done / 1048576.0, total / 1048576.0))
    elif stage == "download":
        sys.stdout.write("\r[%s] Downloading Desktop Goose..." % ("=" * width))
    elif stage == "verify":
        sys.stdout.write("\r[%s] Verifying official ZIP..." % ("=" * width))
    elif stage == "install":
        sys.stdout.write("\r[%s] Installing Desktop Goose..." % ("=" * width))
    sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(description="Set up the official Desktop Goose v0.31 for EveTech.")
    parser.add_argument("archive", nargs="?", help="Import an official Windows ZIP instead of downloading it.")
    parser.add_argument("--yes", action="store_true", help="Install without interactive prompts.")
    args = parser.parse_args()

    print("EveTech Desktop Goose Setup")
    print("Desktop Goose by Samperson:", GOOSE_PAGE)
    if not args.yes:
        try:
            action = "Import the official ZIP" if args.archive else "Download the official Windows ZIP from itch.io"
            if input(action + " and enable Desktop Goose in EveTech? [y/N] ").strip().lower() not in ("y", "yes"):
                return 0
        except (EOFError, KeyboardInterrupt):
            return 1

    result = 0
    progress = None if args.archive else console_progress
    try:
        print("Checking the official archive and setting up Desktop Goose…", flush=True)
        folder = install_goose(args.archive, on_progress=progress)
        Store(data_directory()).update_settings({"desktop_goose_folder": str(folder), "desktop_goose_enabled": "1"})
        if progress:
            print()
        print("Ready. Open or restart EveTech, then go to Settings > Desktop Pet > Preview Goose.")
    except (GooseInstallError, OSError, sqlite3.Error) as error:
        if progress:
            print()
        message = str(error) if isinstance(error, GooseInstallError) else "Could not write EveTech settings."
        print(message)
        print("To import the ZIP in EveTech, open Settings > Desktop Pet > Import Goose ZIP.")
        result = 1
    if not args.yes:
        try:
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    return result


if __name__ == "__main__":
    raise SystemExit(main())
