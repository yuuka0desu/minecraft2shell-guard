"""Prepare dedicated offline smoke clients using official metadata. No user accounts/configs."""
import concurrent.futures
import hashlib
import json
import pathlib
import shutil
import urllib.request
import zipfile
from collect_versions import get, artifact, ROOT

LIVE = ROOT / 'target' / 'live'
LIBS = LIVE / 'libraries'
JAVA21 = pathlib.Path('C:/Program Files/Microsoft/jdk-21.0.9.10-hotspot/bin/java.exe')
JAVA25 = pathlib.Path('C:/Users/Administrator/Desktop/test/tools/jdk-25.0.4.1+1/bin/java.exe')


def allowed(rules):
    if not rules:
        return True
    result = False
    for rule in rules:
        os = rule.get('os', {})
        if os.get('name', 'windows') != 'windows' or 'features' in rule:
            continue
        if os.get('arch', 'x86_64') not in ('x86_64', 'amd64'):
            continue
        result = rule['action'] == 'allow'
    return result


def fetch_lib(lib):
    data = lib.get('downloads', {}).get('artifact')
    if not data:
        group, name, version = lib['name'].split(':')[:3]
        path = group.replace('.', '/') + '/' + name + '/' + version + '/' + name + '-' + version + '.jar'
        data = {'path': path, 'url': lib.get('url', 'https://libraries.minecraft.net/') + path}
    path = LIBS / data['path']
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Reuse only checksum-matching files from existing dependency caches.
        candidates = [pathlib.Path('C:/Users/Administrator/.minecraft/libraries') / data['path'],
                      pathlib.Path('C:/Users/Administrator/.m2/repository') / data['path']]
        for c in candidates:
            if c.is_file() and data.get('sha1') and hashlib.sha1(c.read_bytes()).hexdigest() == data['sha1']:
                shutil.copyfile(c, path)
                break
        else:
            path.write_bytes(get(data['url']))
    if data.get('sha1') and hashlib.sha1(path.read_bytes()).hexdigest() != data['sha1']:
        raise ValueError('Library SHA-1 mismatch: ' + str(path))
    return str(path)


def prepare(version):
    instance = LIVE / ('fabric-' + version)
    instance.mkdir(parents=True, exist_ok=True)
    for sub in ['mods', 'resourcepacks', 'assets', 'natives']:
        (instance / sub).mkdir(exist_ok=True)
    meta = json.loads((ROOT / 'target' / 'versions' / version / 'version.json').read_text())
    loader = json.loads(get('https://meta.fabricmc.net/v2/versions/loader/' + version))[0]['loader']['version']
    fabric = json.loads(get(f'https://meta.fabricmc.net/v2/versions/loader/{version}/{loader}/profile/json'))
    (instance / 'fabric-profile.json').write_text(json.dumps(fabric, indent=2), encoding='utf-8')
    libs = [x for x in meta['libraries'] if allowed(x.get('rules', []))] + fabric['libraries']
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        cp = list(pool.map(fetch_lib, libs))
    cp.append(str(ROOT / 'target' / 'versions' / version / 'client.jar'))
    for path in cp:
        if pathlib.Path(path).name.endswith('-natives-windows.jar'):
            with zipfile.ZipFile(path) as z:
                for n in z.namelist():
                    if n.endswith('.dll'):
                        (instance / 'natives' / pathlib.Path(n).name).write_bytes(z.read(n))
    index = json.loads(get(meta['assetIndex']['url']))
    (instance / 'assets' / 'indexes').mkdir(exist_ok=True)
    (instance / 'assets' / 'indexes' / (meta['assetIndex']['id'] + '.json')).write_text(json.dumps(index))
    def asset(a):
        h = a['hash']; p = instance / 'assets' / 'objects' / h[:2] / h
        if p.exists(): return
        p.parent.mkdir(parents=True, exist_ok=True)
        old = pathlib.Path('C:/Users/Administrator/AppData/Roaming/.minecraft/assets/objects') / h[:2] / h
        if old.exists() and hashlib.sha1(old.read_bytes()).hexdigest() == h: shutil.copyfile(old, p)
        else:
            raw = get('https://resources.download.minecraft.net/' + h[:2] + '/' + h)
            if hashlib.sha1(raw).hexdigest() != h: raise ValueError('Asset checksum mismatch')
            p.write_bytes(raw)
    # Only assets necessary for GUI/font startup, not all sound recordings.
    values = [a for name, a in index['objects'].items() if not name.endswith('.ogg')]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool: list(pool.map(asset, values))
    font = pathlib.Path('C:/Windows/Fonts/arial.ttf')
    with zipfile.ZipFile(instance / 'resourcepacks' / 'guard-smoke.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        pack_format = 34 if version == '1.21.1' else 75
        z.writestr('pack.mcmeta', json.dumps({'pack': {'pack_format': pack_format, 'description': 'Trusted local Arial smoke font', 'min_format': [1, 0], 'max_format': [999, 0], 'supported_formats': [1, 999]}}))
        z.write(font, 'assets/minecraft/font/guard-smoke.ttf')
        z.writestr('assets/minecraft/font/default.json', json.dumps({'providers': [{'type':'ttf','file':'minecraft:guard-smoke.ttf','shift':[0,0],'size':11,'oversample':1}]}))
    (instance / 'options.txt').write_text('version:999999\nresourcePacks:["vanilla","file/guard-smoke.zip"]\nincompatibleResourcePacks:[]\nfullscreen:false\nstartedCleanly:true\nlang:en_us\nsoundCategory_master:0.0\n', encoding='utf-8')
    shutil.copyfile(ROOT / 'target' / 'minecraft2shell-guard-1.0.0.jar', instance / 'mods' / 'minecraft2shell-guard-1.0.0.jar')
    java = JAVA25 if meta.get('javaVersion', {}).get('majorVersion', 21) >= 25 else JAVA21
    argv = [str(java), '-Xmx2G', '-Djava.library.path=' + str(instance / 'natives'), '-Dmixin.debug.export=true', '-cp', ';'.join(cp), fabric['mainClass'], '--username', 'GuardSmoke', '--version', version, '--gameDir', str(instance), '--assetsDir', str(instance / 'assets'), '--assetIndex', meta['assetIndex']['id'], '--uuid', '00000000000000000000000000000001', '--accessToken', '0', '--userType', 'legacy', '--versionType', 'release', '--width', '960', '--height', '540']
    (instance / 'launch.json').write_text(json.dumps(argv, indent=2), encoding='utf-8')
    print('prepared', version, 'Fabric', loader, flush=True)

if __name__ == '__main__':
    import sys
    LIVE.mkdir(parents=True, exist_ok=True)
    LIBS.mkdir(exist_ok=True)
    for version in (sys.argv[1:] or ['1.21.1', '1.21.11', '26.3']): prepare(version)
