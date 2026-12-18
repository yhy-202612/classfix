"""Refresh the offline Lively thumbnail index. Run manually, not during builds."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evetech import wallpaper, wallpaper_online as online


def thumbnail(project):
    path = online.artwork(project, True, Event(), lambda *_: None)
    image = QImage(str(path))
    if image.isNull():
        raise ValueError(f"Cannot decode {project.asset}")
    return image.scaled(384, 216, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation)


def main():
    projects = online.official_catalog()
    if not projects:
        raise ValueError("Empty Lively catalog")
    entries = [*online.PROJECTS, *projects]
    target = wallpaper.wallpaper_assets() / "lively"
    target.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target) as temp, ThreadPoolExecutor(4) as workers:
        for project, image in zip(entries, workers.map(thumbnail, entries)):
            file = Path(temp) / (project.asset + ".jpg")
            if not image.save(str(file), "JPEG", 78):
                raise OSError(file)
        for file in Path(temp).glob("*.jpg"):
            file.replace(target / file.name)
    (target / "catalog.json").write_text(
        json.dumps([item.asset for item in projects], indent=2) + "\n", encoding="utf-8")
    print(f"Updated {len(entries)} covers in {target}. Review catalog changes and remove obsolete JPEGs.")


if __name__ == "__main__":
    main()
