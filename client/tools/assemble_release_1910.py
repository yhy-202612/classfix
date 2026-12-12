"""Rebuild the exact locally verified release ZIP from the official base and patch."""
import hashlib
import json
import os
from pathlib import Path
import urllib.request
import zipfile

REPO = 'yhy-202612/classfix'
RELEASE = 479208366
BASE_ASSET = 868598686
BASE_SHA = 'c3bba1643a501d2a879f57e6ae4491f366e2b02bf829069a25b1b5e0eabc6ab3'
TOKEN = os.environ['GH_TOKEN']
API = 'https://api.github.com/repos/' + REPO


def api(path):
    req = urllib.request.Request(API + path, headers={'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def asset(asset_id, target):
    # Redirects go to a signed download URL. Never forward the token there.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    req = urllib.request.Request(API + '/releases/assets/' + str(asset_id), headers={
        'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/octet-stream'})
    try:
        urllib.request.build_opener(NoRedirect).open(req, timeout=30)
        raise RuntimeError('Expected signed redirect')
    except urllib.error.HTTPError as error:
        if error.code != 302:
            raise
        url = error.headers['Location']
    with urllib.request.urlopen(url, timeout=90) as response, target.open('wb') as output:
        import shutil
        shutil.copyfileobj(response, output)


root = Path('release-assembly')
root.mkdir()
release = api('/releases/' + str(RELEASE))
assert release['draft'] and release['tag_name'] == 'v1.9.10'
names = {a['name']: a['id'] for a in release['assets'] if a['state'] == 'uploaded'}
for name in ['1.9.9-to-1.9.10.zip', 'zip-recipe.json']:
    asset(names[name], root / name)
asset(BASE_ASSET, root / 'base.zip')
assert hashlib.sha256((root / 'base.zip').read_bytes()).hexdigest() == BASE_SHA
recipe = json.loads((root / 'zip-recipe.json').read_text(encoding='utf-8'))
full = root / 'EveTech-1.9.10-Windows-x64.zip'
with zipfile.ZipFile(root / 'base.zip') as base, zipfile.ZipFile(root / '1.9.9-to-1.9.10.zip') as patch, zipfile.ZipFile(full, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as out:
    for item in recipe['entries']:
        name = item['name']
        data = patch.read(name) if name in patch.namelist() else base.read(name)
        assert len(data) == item['size'] and hashlib.sha256(data).hexdigest() == item['sha256'], name
        info = zipfile.ZipInfo(name, tuple(item['date_time']))
        info.create_system = item['create_system']
        info.external_attr = item['external_attr']
        info.internal_attr = item['internal_attr']
        info.compress_type = zipfile.ZIP_DEFLATED
        out.writestr(info, data, compresslevel=6)
assert full.stat().st_size == recipe['size']
assert hashlib.sha256(full.read_bytes()).hexdigest() == recipe['sha256']
print('Exact full ZIP verified', recipe['sha256'])
