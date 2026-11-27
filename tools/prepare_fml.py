"""Install vendor-signed FML installers into dedicated smoke instances only."""
import concurrent.futures
import json
import pathlib
import shutil
import subprocess
import sys
from prepare_live import ROOT, LIVE, JAVA21, JAVA25, get, fetch_lib
from minecraft_launcher_lib import command


def prepare(loader, mc, build):
    instance = LIVE / (loader + '-' + mc)
    instance.mkdir(parents=True, exist_ok=True)
    versions = instance / 'versions' / mc
    versions.mkdir(parents=True, exist_ok=True)
    source = ROOT / 'target' / 'versions' / mc
    shutil.copyfile(source / 'version.json', versions / (mc + '.json'))
    shutil.copyfile(source / 'client.jar', versions / (mc + '.jar'))
    base = LIVE / ('fabric-' + mc)
    for sub in ['assets', 'natives', 'resourcepacks']:
        shutil.copytree(base / sub, instance / sub, dirs_exist_ok=True)
    shutil.copyfile(base / 'options.txt', instance / 'options.txt')
    libs = instance / 'libraries'
    shutil.copytree(LIVE / 'libraries', libs, dirs_exist_ok=True)
    (instance / 'launcher_profiles.json').write_text('{"profiles":{}}')
    url = (f'https://maven.neoforged.net/releases/net/neoforged/neoforge/{build}/neoforge-{build}-installer.jar' if loader == 'neoforge' else f'https://maven.minecraftforge.net/net/minecraftforge/forge/{build}/forge-{build}-installer.jar')
    installer = instance / 'installer.jar'
    if not installer.exists(): installer.write_bytes(get(url))
    import zipfile
    with zipfile.ZipFile(installer) as z:
        profile = json.loads(z.read('install_profile.json'))
        loader_meta = json.loads(z.read('version.json'))
        for n in z.namelist():
            if n.startswith('maven/') and not n.endswith('/'):
                p = libs / n.removeprefix('maven/')
                p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(z.read(n))
    all_libs = profile.get('libraries', []) + loader_meta.get('libraries', [])
    def prefetch(lib):
        data = lib.get('downloads', {}).get('artifact', {})
        if data and not data.get('url'):
            local = libs / data['path']
            # Empty URL also denotes processor-generated client artifacts; installer creates them.
            return
        p = fetch_lib(lib)
        relative = pathlib.Path(p).relative_to(LIVE / 'libraries')
        dest = libs / relative; dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool: list(pool.map(prefetch, all_libs))
    java = JAVA25 if mc.startswith('26.') else JAVA21
    flag = '--install-client' if loader == 'neoforge' else '--installClient'
    installed = instance / 'versions' / loader_meta['id'] / (loader_meta['id'] + '.json')
    if not installed.exists():
        result = subprocess.run([str(java), '-jar', str(installer), flag, str(instance)], cwd=instance, capture_output=True, text=True, timeout=900)
        (instance / 'installer-output.txt').write_text(result.stdout + '\n' + result.stderr, encoding='utf-8')
        if result.returncode: raise RuntimeError('Installer failed; see ' + str(instance / 'installer-output.txt'))
    (instance / 'mods').mkdir(exist_ok=True)
    shutil.copyfile(ROOT / 'target' / 'minecraft2shell-guard-1.0.0.jar', instance / 'mods' / 'minecraft2shell-guard-1.0.0.jar')
    options = {'username':'GuardSmoke','uuid':'00000000000000000000000000000001','token':'0','executablePath':str(java), 'jvmArguments':['-Xmx2G','-Dmixin.debug.export=true'], 'gameDirectory':str(instance), 'customResolution': True,'resolutionWidth':'960','resolutionHeight':'540'}
    argv = command.get_minecraft_command(loader_meta['id'], str(instance), options)
    (instance / 'launch.json').write_text(json.dumps(argv, indent=2), encoding='utf-8')
    print('prepared', loader, mc, build, flush=True)

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    prepare(*sys.argv[1:])
