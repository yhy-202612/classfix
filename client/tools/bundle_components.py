"""Stage verified upstream files, keeping GPL sources beside the release."""
import argparse
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evetech.components import APO_INSTALLER, APO_SHA256
from evetech.update import sha256_of

BASE = "https://sourceforge.net/projects/equalizerapo/files/1.4.2/"
SOURCE = "EqualizerAPO-src-1.4.2.zip"
SOURCE_SHA256 = "bacd5c78be71f3aaab010684ab39f0e5c1bbb45fcd75cbb92c103a145a731dc4"
SDK_VERSION = "1.0.3537.50"
SDK_FILE = f"microsoft.web.webview2.{SDK_VERSION}.nupkg"
SDK_URL = f"https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/{SDK_VERSION}/{SDK_FILE}"
SDK_SHA256 = "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa"


def fetch(cache, name, digest, url=None):
    path = cache / name
    if not path.is_file():
        cache.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            part = Path(tmp) / name
            with urllib.request.urlopen(url or BASE + name + "/download", timeout=90) as response:
                with part.open("wb") as stream:
                    shutil.copyfileobj(response, stream)
            if sha256_of(part) != digest:
                raise ValueError(f"Invalid download: {name}")
            part.replace(path)
    if sha256_of(path) != digest:
        raise ValueError(f"Invalid cached file: {name}")
    return path


def bundle_transfer(app, cache):
    # The runtime comes from Windows. Ship only the loader, COM types and notice.
    dest = app / "tools" / "transfer"
    dest.mkdir(parents=True, exist_ok=True)
    with ZipFile(fetch(cache, SDK_FILE, SDK_SHA256, SDK_URL)) as sdk:
        for name in ("WebView2.tlb", "runtimes/win-x64/native/WebView2Loader.dll", "LICENSE.txt"):
            (dest / Path(name).name).write_bytes(sdk.read(name))


def bundle(app, cache, sources):
    tools = app / "tools"
    licenses = app / "licenses"
    if any(app.rglob("GooseDesktop.exe")):
        raise ValueError("Build from a clean tree without a user's Desktop Goose copy")
    bundle_transfer(app, cache)
    installer = fetch(cache, APO_INSTALLER, APO_SHA256)
    source = fetch(cache, SOURCE, SOURCE_SHA256)
    for directory in (tools, licenses, sources):
        directory.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(installer, tools / APO_INSTALLER)
    if source.resolve() != (sources / SOURCE).resolve():
        shutil.copyfile(source, sources / SOURCE)
    with ZipFile(source) as archive:
        (licenses / "EqualizerAPO-GPL-2.txt").write_bytes(archive.read("License.txt"))
    (licenses / "EqualizerAPO.txt").write_text(
        "Equalizer APO 1.4.2, unmodified Windows installer by Jonas Thedering.\n"
        "GNU GPL v2. See EqualizerAPO-GPL-2.txt.\n"
        f"Corresponding source {SOURCE} is available alongside this release at\n"
        "https://github.com/yhy-202612/classfix/releases\n" + BASE + SOURCE + "/download\n",
        encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "evetech")
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--transfer-only", action="store_true")
    args = parser.parse_args()
    if args.transfer_only:
        bundle_transfer(args.app, args.cache)
    else:
        bundle(args.app, args.cache, args.sources or args.app.parent / "sources")
