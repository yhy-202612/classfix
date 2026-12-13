"""Build the small, version-pinned Windows downloader after generating the full ZIP."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evetech import VERSION
from evetech.components import APO_INSTALLER, APO_SHA256
from evetech.update import sha256_of
from tools.bundle_components import SOURCE, SOURCE_SHA256

REFS = ("mscorlib", "System", "System.Core", "System.Drawing", "System.Net.Http",
        "System.Windows.Forms", "System.IO.Compression", "System.IO.Compression.FileSystem")


def constants(release):
    import hashlib
    archive = release / f"EveTech-{VERSION}-Windows-x64.zip"
    meta = json.loads((release / "update.json").read_text(encoding="utf-8"))
    size, digest = archive.stat().st_size, sha256_of(archive)
    if (VERSION, size, digest) != (meta["version"], meta["size"], meta["sha256"]):
        raise ValueError("Manifest does not match this build")
    if sha256_of(release / SOURCE) != SOURCE_SHA256:
        raise ValueError("Include the corresponding Equalizer APO source in this release")
    with ZipFile(archive) as package:
        names = package.namelist()
        for filename in ("EveTech.exe", "tools/EveTechGooseMod.dll", "tools/EveTechGoose.exe",
                         "tools/ffprobe.exe", "licenses/EqualizerAPO-GPL-2.txt"):
            package.getinfo("EveTech/" + filename)
        if any(n.lower().endswith("/goosedesktop.exe") for n in names):
            raise ValueError("Desktop Goose must be downloaded from the author")
        if hashlib.sha256(package.read("EveTech/tools/" + APO_INSTALLER)).hexdigest() != APO_SHA256:
            raise ValueError("Wrong APO installer")
    return f"""[assembly:System.Reflection.AssemblyVersion("{VERSION}.0")]
namespace EveTechSetup {{
    internal static class Release {{
        internal const string Version = "{VERSION}", Hash = "{digest}", Installer = "{APO_INSTALLER}";
        internal const long Size = {size}L;
    }}
}}
"""


def build(args):
    release = args.release.resolve()
    setup = ROOT / "setup"
    output = release / "EveTechSetup.exe"
    compiler = [args.csc] if not args.dotnet else [args.dotnet, args.csc]
    options = ["-nologo", "-noconfig", "-nostdlib", "-optimize+", "-langversion:5", "-codepage:65001",
               "-target:winexe", "-platform:x64", f"-win32manifest:{setup / 'app.manifest'}",
               f"-win32icon:{args.icon}", f"-out:{output}"]
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "Release.cs"
        source.write_text(constants(release), encoding="utf-8")
        subprocess.run(compiler + options + [f"-r:{args.framework / (name + '.dll')}" for name in REFS]
                       + [str(setup / "Download.cs"), str(setup / "Setup.cs"), str(source)], check=True)
    checksum = release / "sha256.txt"
    lines = [line for line in checksum.read_text(encoding="utf-8").splitlines()
             if not line.endswith(("  " + output.name, "  " + SOURCE))]
    for path in (release / SOURCE, output):
        lines.append(f"{sha256_of(path)}  {path.name}")
    checksum.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    framework = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--icon", type=Path, default=ROOT / "build/EveTech.ico")
    parser.add_argument("--framework", type=Path, default=framework)
    parser.add_argument("--dotnet")
    parser.add_argument("--csc", default=str(framework / "csc.exe"))
    build(parser.parse_args())
