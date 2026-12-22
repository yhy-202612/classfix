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
    assert (tag, release_id) == ('v1.9.38', 492611762)
    staged = Path('release-input')
    shutil.copyfile(staged / '1.9.37-to-1.9.38.zip', root / 'patch.zip')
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

    source = root / 'EqualizerAPO-src-1.4.2.zip'
    download(889526432, source)
    checks = {name: digest for digest, name in
              (line.split() for line in (staged / 'sha256.txt').read_text().splitlines())}
    files = [source, staged / '1.9.37-to-1.9.38.zip', staged / '1.9.36-to-1.9.38.zip', staged / '1.9.33-to-1.9.38.zip', staged / '1.9.35-to-1.9.38.zip',
             staged / 'EveTechSetup.exe', staged / 'update.json', staged / 'sha256.txt',
             staged / 'zip-recipe.json']
    checks.update({'sha256.txt': 'f978b3c61605119d9739f754d3252042cc0c27bb711b56a5bef7fc0a47e57897', 'update.json': '87792187956fd97f046a94ecb95cc6fbf866ef53d2e282c19eed82d48c10c002', 'zip-recipe.json': 'e61666086a969b9c967a3e6a598f5e63e161d607428e745c4d1304477ecd25d7'})
    for path in [*files, full]:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == checks[path.name], path.name
    uploaded = {a['name']: a.get('digest') for a in release['assets']}
    for path in files:
        if uploaded.get(path.name) == 'sha256:' + checks[path.name]:
            continue
        subprocess.run(['gh', 'release', 'upload', tag, str(path), '--repo', REPO], check=True)


if __name__ == '__main__':
    main()
