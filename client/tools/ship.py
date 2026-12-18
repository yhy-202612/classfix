"""EveTech 一条命令发布流水线：test → build → package → publish。

    python tools/ship.py test                       # 20 秒内的本地门槛
    python tools/ship.py build  --out dist          # PyInstaller 目录式构建
    python tools/ship.py package --dist dist --previous 1.9.11.2 --base-dir <旧版目录>
    python tools/ship.py publish --previous 1.9.11.2 --notes 说明.md
    python tools/ship.py all --previous 1.9.11.2 --notes 说明.md

约定：版本号取自 evetech.VERSION；发布只提交与 main 有差异的文件；
完整包由 GitHub Actions（assemble-release.yml）用旧版全量包 + 本次增量重建并校验，
所以本机只上传约 3.5 MB 的增量和清单。
"""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "yhy-202612/classfix"
ASSEMBLE_WORKFLOW = "assemble-release.yml"
SKIP = {"__pycache__", ".venv", "build", "dist", "node_modules", ".git", "release", "delta"}
PACKAGE_SKIP = re.compile(r"(\.pyc$|~$|\.tmp$)")


# --------------------------------------------------------------------- helpers
def version():
    text = (ROOT / "evetech" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'VERSION = "([^"]+)"', text).group(1)


def token():
    value = os.environ.get("GITHUB_TOKEN") or os.environ.get("CLASSFIX_PUBLISH_TOKEN")
    if not value:
        raise SystemExit("缺少 GITHUB_TOKEN，无法访问 GitHub。")
    return value


def api(method, path, body=None, timeout=60):
    url = path if path.startswith("https://") else f"https://api.github.com/repos/{REPO}{path}"
    if not url.startswith(("https://api.github.com/", "https://uploads.github.com/")):
        raise SystemExit(f"拒绝访问未授权地址：{url}")
    data = None
    headers = {"Authorization": "Bearer " + token(), "Accept": "application/vnd.github+json"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        if response.status == 204:
            return None
        return json.load(response)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git_blob(text):
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def run(command, **kwargs):
    print("→", " ".join(str(item) for item in command), flush=True)
    subprocess.run(command, check=True, **kwargs)


# ------------------------------------------------------------------- subcommands
def cmd_test(args):
    """默认只跑 20 秒内的门槛；额外用例按 --tests-seconds 单独计时。"""
    started = time.monotonic()
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    run([sys.executable, "tools/quick_check.py"] + (["--exe", args.exe] if args.exe else []),
        cwd=ROOT, env=env, timeout=args.seconds)
    gate = time.monotonic() - started
    if gate > args.seconds:
        raise SystemExit(f"快速检查超出 {args.seconds}s 预算（{gate:.1f}s）。")
    if args.tests:
        run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args.tests],
            cwd=ROOT, env=env, timeout=args.tests_seconds)
    print(f"test 通过：门槛 {gate:.1f}s" + (f"，附加用例 {time.monotonic() - started - gate:.1f}s" if args.tests else ""))


def cmd_build(args):
    out = Path(args.out).resolve()
    if (out / "EveTech" / "EveTech.exe").exists() and not args.force:
        raise SystemExit(f"{out} 已有构建，换目录或加 --force。")
    work = Path(tempfile.mkdtemp(prefix="evetech-build-"))
    python = args.python or sys.executable
    icon = work / "EveTech.ico"
    version_file = work / "version.txt"
    run([python, str(ROOT / "tools" / "build_icon.py"), str(icon)])
    run([python, str(ROOT / "tools" / "make_version_info.py"), str(version_file)])
    run([python, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--noupx",
         "--name", "EveTech", "--icon", str(icon), "--version-file", str(version_file),
         "--paths", str(ROOT), "--distpath", str(out), "--workpath", str(work / "work"),
         "--specpath", str(work), "--hidden-import", "comtypes.client.dynamic",
         "--hidden-import", "pythoncom", "--hidden-import", "win32com.client",
         "--collect-data", "pywv2", "--hidden-import", "pywv2",
         "--exclude-module", "PySide6.QtWebEngineCore",
         "--exclude-module", "PySide6.QtWebEngineWidgets",
         "--exclude-module", "PySide6.QtWebEngineQuick",
         "--exclude-module", "PySide6.QtWebChannel", str(ROOT / "main.py")])
    app = out / "EveTech"
    shutil.copytree(ROOT / "examples", app / "examples", dirs_exist_ok=True)
    shutil.copytree(ROOT / "licenses", app / "licenses", dirs_exist_ok=True)
    wallpapers = ROOT.parent / "wallpapers"
    if wallpapers.is_dir():
        shutil.copytree(wallpapers, app / "wallpapers", dirs_exist_ok=True)
    base = Path(args.base_dir) if args.base_dir else None
    if base and (base / "tools").is_dir():
        shutil.copytree(base / "tools", app / "tools", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("DesktopGoose", "EqualizerAPO-x64-*.exe"))
    run([python, str(ROOT / "tools" / "bundle_components.py"), str(app)])
    run([python, str(ROOT / "tools" / "write_package_meta.py"), str(app)])
    exe = app / "EveTech.exe"
    built = exe.read_bytes()
    print(f"build 完成：{exe}（{len(built) // 1024} KiB）")


def cmd_package(args):
    dist = Path(args.dist).resolve()
    current, previous = version(), args.previous
    notes = Path(args.notes).resolve()
    release = ROOT / "release"
    deltas = ROOT / "delta"
    run([sys.executable, str(ROOT / "tools" / "release.py"), "--source", str(dist),
         "--output", str(release), "--notes", str(notes),
         "--base-url", f"https://github.com/{REPO}/releases/download/v{current}/"])
    run([sys.executable, str(ROOT / "tools" / "make_delta.py"), "--old", str(Path(args.base_dir).resolve()),
         "--new", str(dist), "--out", str(deltas), "--full-size",
         str((release / f"EveTech-{current}-Windows-x64.zip").stat().st_size),
         "--patch-url", f"https://github.com/{REPO}/releases/download/v{current}/{previous}-to-{current}.zip",
         "--update-json", str(release / "update.json")])
    patch = deltas / f"{previous}-to-{current}.zip"
    full = release / f"EveTech-{current}-Windows-x64.zip"
    entries = []
    with zipfile.ZipFile(full) as bundle, zipfile.ZipFile(patch) as delta:
        meta = json.loads(delta.read("patch.json"))
        for item in bundle.infolist():
            data = bundle.read(item)
            relative = item.filename.split("/", 1)[1]
            source = delta if relative in meta["files"] else Path(args.base_dir) / relative
            actual = delta.read(item.filename) if relative in meta["files"] else source.read_bytes()
            if actual != data:
                raise SystemExit(f"增量无法还原：{relative}")
            entries.append({"name": item.filename, "size": item.file_size,
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "date_time": item.date_time, "create_system": item.create_system,
                            "external_attr": item.external_attr, "internal_attr": item.internal_attr})
    recipe = {"entries": entries, "size": full.stat().st_size, "sha256": sha256(full), "name": full.name}
    (release / "zip-recipe.json").write_text(json.dumps(recipe), encoding="utf-8")
    (release / "sha256.txt").write_text(
        "".join(f"{sha256(path)}  {path.name}\n" for path in (full, patch)), encoding="utf-8")
    print(f"package 完成：{full.name} {recipe['size']} 字节 {recipe['sha256'][:12]}…；增量 {patch.name}")


def repo_root():
    """Paths in the repository start one level above this client directory."""
    return ROOT.parent if (ROOT.parent / "client").is_dir() else ROOT


def changed_files():
    base = repo_root()
    tree = api("GET", "/git/trees/main?recursive=1")
    if tree["truncated"]:
        raise SystemExit("main 的目录树过大，无法比对；请手动指定文件。")
    tracked = {entry["path"]: entry["sha"] for entry in tree["tree"] if entry["type"] == "blob"}
    changed, added = [], []
    for path, digest in sorted(tracked.items()):
        file = base / path
        if not file.is_file():
            continue
        data = file.read_bytes()
        try:
            text = data.decode("utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError:
            # Binary asset: compare the raw blob hash and stop there.
            raw = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            if raw != digest:
                changed.append(path)
            continue
        if git_blob(text) != digest:
            # Repository blobs may keep CRLF; compare the decoded text, not the hash alone.
            remote = api("GET", f"/git/blobs/{digest}")
            stored = base64.b64decode(remote["content"]).decode("utf-8").replace("\r\n", "\n")
            if stored != text:
                changed.append(path)
    for file in sorted(base.rglob("*")):
        if not file.is_file() or SKIP & set(file.parts) or PACKAGE_SKIP.search(file.name):
            continue
        relative = file.relative_to(base).as_posix()
        if relative not in tracked:
            added.append(relative)
    return changed + added


def publish(args):
    current, previous = version(), args.previous
    tag, notes = f"v{current}", Path(args.notes).read_text(encoding="utf-8-sig").strip()
    files = args.files or changed_files()
    if not files:
        raise SystemExit("没有与 main 不同的文件，未提交。")
    print("发布文件：\n  " + "\n  ".join(files))
    main = api("GET", "/git/ref/heads/main")["object"]["sha"]
    parent = api("GET", f"/git/commits/{main}")
    entries = []
    for path in files:
        data = (repo_root() / path).read_bytes()
        try:
            text = data.decode("utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError:
            blob = api("POST", "/git/blobs", {
                "content": base64.b64encode(data).decode("ascii"),
                "encoding": "base64",
            })
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        else:
            entries.append({"path": path, "mode": "100644", "type": "blob", "content": text})
    tree = api("POST", "/git/trees", {"base_tree": parent["tree"]["sha"], "tree": entries})
    commit = api("POST", "/git/commits",
                 {"message": args.message or f"release: EveTech {current}", "tree": tree["sha"], "parents": [main]})
    release = api("POST", "/releases", {"tag_name": tag, "target_commitish": commit["sha"],
                                        "name": f"EveTech {current}", "body": notes, "draft": True,
                                        "prerelease": False, "make_latest": "false"})
    print(f"草稿 {release['id']}，提交 {commit['sha']}")

    release_dir = ROOT / "release"
    uploads = [(f"{previous}-to-{current}.zip", ROOT / "delta" / f"{previous}-to-{current}.zip")]
    uploads += [(name, release_dir / name) for name in ("zip-recipe.json", "update.json", "sha256.txt")]
    for name, file in uploads:
        with open(file, "rb") as handle:
            data = handle.read()
        request = urllib.request.Request(
            f"https://uploads.github.com/repos/{REPO}/releases/{release['id']}/assets?name={name}",
            data=data, method="POST",
            headers={"Authorization": "Bearer " + token(), "Content-Type": "application/octet-stream",
                     "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=300) as response:
            print(f"上传 {name} {len(data)} 字节 ({response.status})")

    prior = api("GET", f"/releases/tags/v{previous}")
    base = next((item for item in prior["assets"] if item["name"] == f"EveTech-{previous}-Windows-x64.zip"), None)
    if not base:
        raise SystemExit(f"v{previous} 缺少完整包，无法差值组包。")
    api("PATCH", "/git/refs/heads/main", {"sha": commit["sha"], "force": False})
    if api("GET", "/git/ref/heads/main")["object"]["sha"] != commit["sha"]:
        raise SystemExit("main 更新校验失败。")
    runs = api("GET", f"/actions/workflows/{ASSEMBLE_WORKFLOW}/runs?per_page=1")
    before = runs["workflow_runs"][0]["id"] if runs.get("workflow_runs") else 0
    api("POST", f"/actions/workflows/{ASSEMBLE_WORKFLOW}/dispatches", {"ref": "main", "inputs": {
        "version": tag, "release_id": str(release["id"]), "base_asset": str(base["id"]),
        "base_sha256": base["digest"].replace("sha256:", "")}})
    run_url = None
    for _ in range(72):
        time.sleep(5)
        listing = api("GET", f"/actions/workflows/{ASSEMBLE_WORKFLOW}/runs?per_page=5")
        found = next((item for item in listing.get("workflow_runs", []) if item["id"] > before), None)
        if not found:
            continue
        if found["status"] == "completed":
            if found["conclusion"] != "success":
                raise SystemExit(f"云端组包失败：{found['html_url']}")
            run_url = found["html_url"]
            break
    if not run_url:
        raise SystemExit("等待云端组包超时，可稍后手动重跑。")

    recipe = json.loads((release_dir / "zip-recipe.json").read_text(encoding="utf-8"))
    assets = api("GET", f"/releases/{release['id']}")["assets"]
    built = next((item for item in assets if item["name"] == recipe["name"]), None)
    if not built or built["size"] != recipe["size"] or built["digest"] != "sha256:" + recipe["sha256"]:
        raise SystemExit("远程完整包与本地校验值不一致。")
    try:
        existing_tag = api("GET", f"/git/ref/tags/{tag}")
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        existing_tag = None
    if existing_tag is None:
        api("POST", "/git/refs", {"ref": f"refs/tags/{tag}", "sha": commit["sha"]})
    api("PATCH", f"/releases/{release['id']}", {"draft": False, "prerelease": False, "make_latest": "true"})
    visible = api("GET", f"/releases/tags/{tag}")
    if visible["draft"] or visible["prerelease"] or visible["target_commitish"] != commit["sha"]:
        raise SystemExit("发布状态校验失败。")
    print(f"publish 完成：{visible['html_url']}\n组包任务：{run_url}")


def cmd_publish(args):
    publish(args)


def cmd_all(args):
    cmd_test(args)
    args.out = str(ROOT / "dist")
    cmd_build(args)
    args.dist = args.out
    cmd_package(args)
    publish(args)


def main(argv=None):
    parser = argparse.ArgumentParser(description="EveTech 精简发布流水线")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(item):
        item.add_argument("--previous", help="上一个正式版本，如 1.9.11.2")
        item.add_argument("--notes", help="发布说明 markdown 文件")
        item.add_argument("--base-dir", help="上一个版本解压目录（生成增量用）")

    test = sub.add_parser("test", help="20 秒内的本地门槛")
    test.add_argument("--seconds", type=int, default=20)
    test.add_argument("--exe", help="额外验证打包后的 EveTech.exe")
    test.add_argument("--tests", nargs="*", help="额外用例文件（单独计时）")
    test.add_argument("--tests-seconds", type=int, default=120, help="额外用例超时秒数")
    test.set_defaults(func=cmd_test)

    build = sub.add_parser("build", help="PyInstaller 目录式构建")
    build.add_argument("--out", default=str(ROOT / "dist"))
    build.add_argument("--python", help="构建用 Python（默认当前解释器）")
    build.add_argument("--base-dir", help="从旧版复制 tools 目录")
    build.add_argument("--force", action="store_true")
    build.set_defaults(func=cmd_build)

    package = sub.add_parser("package", help="全量包、增量、重建清单")
    package.add_argument("--dist", default=str(ROOT / "dist" / "EveTech"))
    common(package)
    package.set_defaults(func=cmd_package)

    pub = sub.add_parser("publish", help="提交源码、草稿、上传、云端组包、正式发布")
    pub.add_argument("--files", nargs="*", help="指定提交文件（默认自动比对 main）")
    pub.add_argument("--message", help="提交说明")
    common(pub)
    pub.set_defaults(func=cmd_publish)

    every = sub.add_parser("all", help="test + build + package + publish")
    every.add_argument("--python", help="构建用 Python")
    every.add_argument("--seconds", type=int, default=20)
    every.add_argument("--tests", nargs="*")
    every.add_argument("--tests-seconds", type=int, default=120)
    every.add_argument("--force", action="store_true")
    every.add_argument("--files", nargs="*")
    every.add_argument("--message")
    common(every)
    every.set_defaults(func=cmd_all)

    args = parser.parse_args(argv)
    for name in ("previous", "notes", "base_dir"):
        if getattr(args, "func", None) in (cmd_package, cmd_publish, cmd_all) and not getattr(args, name, None):
            if name == "base_dir" and args.func is cmd_publish:
                continue
            parser.error(f"--{name.replace('_', '-')} 必填")
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
