"""Download official metadata and client bytecode for read-only compatibility audits."""
import concurrent.futures
import hashlib
import json
import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / 'target' / 'versions'
URL = 'https://piston-meta.mojang.com/mc/game/version_manifest_v2.json'


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Minecraft2ShellGuard build audit)'}), timeout=120) as response:
        return response.read()


def artifact(data, path):
    if not path.exists() or hashlib.sha1(path.read_bytes()).hexdigest() != data['sha1']:
        raw = get(data['url'])
        if hashlib.sha1(raw).hexdigest() != data['sha1']:
            raise ValueError('Official SHA-1 mismatch: ' + data['url'])
        path.write_bytes(raw)
    return str(path)


def collect(v):
    dest = CACHE / v['id']
    dest.mkdir(parents=True, exist_ok=True)
    raw = get(v['url'])
    if hashlib.sha1(raw).hexdigest() != v['sha1']:
        raise ValueError('Metadata SHA-1 mismatch')
    (dest / 'version.json').write_bytes(raw)
    meta = json.loads(raw)
    row = {'version': v['id'], 'metadata_url': v['url'], 'metadata_sha1': v['sha1'],
           'java': meta.get('javaVersion'), 'client': artifact(meta['downloads']['client'], dest / 'client.jar'),
           'freetype': [x['name'] for x in meta['libraries'] if ':lwjgl-freetype:' in x['name']],
           'targets': {}}
    mapping = meta['downloads'].get('client_mappings')
    if mapping:
        path = artifact(mapping, dest / 'client.txt')
        for line in pathlib.Path(path).read_text(encoding='utf-8').splitlines():
            if not line.startswith(' ') and ' -> ' in line and any(t in line for t in ['TrueTypeGlyphProvider', 'NativeImage', 'FreeTypeUtil']):
                name, obf = line[:-1].split(' -> ')
                row['targets'][name] = obf
    else:
        row['targets'] = {x: x for x in ['com.mojang.blaze3d.font.TrueTypeGlyphProvider', 'com.mojang.blaze3d.platform.NativeImage', 'net.minecraft.client.gui.font.providers.TrueTypeGlyphProviderDefinition', 'com.mojang.blaze3d.font.FreeTypeUtil']}
    print('collected', v['id'], row['targets'], flush=True)
    return row


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    raw = get(URL)
    manifest = json.loads(raw)
    (CACHE / 'manifest.json').write_bytes(raw)
    versions = [v for v in manifest['versions'] if v['type'] == 'release' and (v['id'] == '1.21' or v['id'].startswith('1.21.') or v['id'] in ['26.1', '26.1.1', '26.1.2', '26.2', '26.3'])]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(collect, versions))
    (ROOT / 'compatibility-input.json').write_text(json.dumps({'source': URL, 'versions': rows}, ensure_ascii=False, indent=2), encoding='utf-8')

if __name__ == '__main__':
    main()
