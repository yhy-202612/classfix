"""Rebuild the exact local release ZIP from the base release, patch and recipe.

Environment:
    RELEASE_ID   draft release id holding the patch, recipe, update.json and sha256.txt
    BASE_ASSET   asset id of the previous full EveTech ZIP
    BASE_SHA256  expected sha256 of that previous full ZIP
    TAG          release tag, e.g. v1.9.11
"""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
import urllib.error
import urllib.request
import zipfile

REPO = 'yhy-202612/classfix'
TOKEN = os.environ['GH_TOKEN']
API = 'https://api.github.com/repos/' + REPO


def api(path):
    request = urllib.request.Request(API + path, headers={
        'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def download(asset_id, target):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    request = urllib.request.Request(API + '/releases/assets/' + str(asset_id), headers={
        'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/octet-stream'})
    try:
        urllib.request.build_opener(NoRedirect).open(request, timeout=30)
        raise RuntimeError('Expected signed redirect')
    except urllib.error.HTTPError as error:
        if error.code != 302:
            raise
        url = error.headers['Location']
    with urllib.request.urlopen(url, timeout=90) as response, target.open('wb') as output:
        shutil.copyfileobj(response, output)


def main():
    release_id = int(os.environ['RELEASE_ID'])
    tag = os.environ['TAG']
    root = Path('release-assembly')
    root.mkdir()
    release = api('/releases/' + str(release_id))
    assert release['draft'] and release['tag_name'] == tag, release['tag_name']
    assert (tag, release_id) == ('v1.9.40', 494791647)
    assert release['target_commitish'] == '575e371306cd503f83cd54ba516e84938987a18c'
    assert release['author']['login'] == 'ltxfish'
    staged = Path('release-input')
    shutil.copyfile(staged / '1.9.38-to-1.9.40.zip', root / 'patch.zip')
    shutil.copyfile(staged / 'zip-recipe.json', root / 'zip-recipe.json')
    download(int(os.environ['BASE_ASSET']), root / 'base.zip')
    assert hashlib.sha256((root / 'base.zip').read_bytes()).hexdigest() == os.environ['BASE_SHA256']
    recipe = json.loads((root / 'zip-recipe.json').read_text(encoding='utf-8'))
    full = root / recipe['name']
    with zipfile.ZipFile(root / 'base.zip') as base, \
            zipfile.ZipFile(root / 'patch.zip') as patch, \
            zipfile.ZipFile(full, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for item in recipe['entries']:
            name = item['name']
            data = patch.read(name) if name in patch.namelist() else base.read(name)
            assert len(data) == item['size'], name
            assert hashlib.sha256(data).hexdigest() == item['sha256'], name
            info = zipfile.ZipInfo(name, tuple(item['date_time']))
            info.create_system = item['create_system']
            info.external_attr = item['external_attr']
            info.internal_attr = item['internal_attr']
            info.compress_type = zipfile.ZIP_DEFLATED
            output.writestr(info, data, compresslevel=6)
    assert full.stat().st_size == recipe['size'], full.stat().st_size
    assert hashlib.sha256(full.read_bytes()).hexdigest() == recipe['sha256']
    print('Exact full ZIP verified', recipe['sha256'])


    assert recipe['sha256'] == 'fff124872175d8500bc93362524e808d58b0b59935c21443942cfd649bebe3d5'
    with zipfile.ZipFile(full) as package:
        package.extractall(root / 'check')
    app = (root / 'check/EveTech/EveTech.exe').resolve()
    smoke = (root / 'smoke.json').resolve()
    env = {k: v for k, v in os.environ.items() if k not in ('GH_TOKEN', 'GITHUB_TOKEN')}
    env['EVETECH_DATA_DIR'] = str((root / 'profile').resolve())
    subprocess.run([str(app), '--quick-smoke-test', str(smoke)], cwd=app.parent, env=env, timeout=80, check=True)
    report = json.loads(smoke.read_text(encoding='utf-8'))
    assert report['window'] and report['version'] == '1.9.40' and report['transfer_sdk']
    print('Windows smoke passed', report)
    source = root / 'EqualizerAPO-src-1.4.2.zip'
    download(920928352, source)
    checks = {name: digest for digest, name in
              (line.split() for line in (staged / 'sha256.txt').read_text().splitlines())}
    checks.update({'update.json': '7a8be444bfe6b4de3a461c792c48c0af4950446623624b04467366ed80a55143', 'zip-recipe.json': 'd7be7de204d5ae28d2a122e77f2f07f4c850fa50e2b2db6af92a07fd83ef9c2c', 'sha256.txt': 'e713388f0799a54c0a6a46f062288e3843274c468c51d1813c612691280e87c3'})
    files = [source, *sorted(staged.iterdir())]
    assert {p.name for p in files + [full]} == set(checks)
    for path in files + [full]:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == checks[path.name], path.name
    print('All 12 local SHA-256 digests verified', flush=True)
    # Ensure the downloader displays its main window without starting an install.
    subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', """
        $ErrorActionPreference = 'Stop'
        $app = Start-Process -FilePath (Resolve-Path 'release-input/EveTechSetup.exe').Path -PassThru
        try {
            for ($i=0; $i -lt 100; $i++) {
                Start-Sleep -Milliseconds 200
                $app.Refresh()
                if ($app.HasExited) { throw 'Downloader exited before showing the window' }
                if ($app.MainWindowTitle -like 'EveTech*') { break }
            }
            if ($app.MainWindowTitle -notlike 'EveTech*') { throw 'Downloader window missing' }
            if (!$app.CloseMainWindow() -or !$app.WaitForExit(10000) -or $app.ExitCode -ne 0) {
                throw 'Downloader did not close cleanly'
            }
            Write-Host 'Windows downloader startup and exit passed'
        } finally {
            if (!$app.HasExited) { $app.Kill() }
        }
    """], check=True, env=env, timeout=45)
    uploaded = {a['name']: a.get('digest') for a in release['assets']}
    for path in files:
        if uploaded.get(path.name) != 'sha256:' + checks[path.name]:
            subprocess.run(['gh', 'release', 'upload', tag, str(path), '--repo', REPO], check=True)


if __name__ == '__main__':
    main()
