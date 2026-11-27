"""Create compact deliverables; never redistribute Minecraft binaries, fonts, or credentials."""
import hashlib
import json
import pathlib
import shutil
import xml.etree.ElementTree as ET
import zipfile
from collect_versions import ROOT

OUT = ROOT / 'dist'
OUT.mkdir(exist_ok=True)
jar = ROOT / 'target' / 'minecraft2shell-guard-1.0.0.jar'
shutil.copyfile(jar, OUT / jar.name)
static = json.loads((ROOT / 'compatibility-report.json').read_text())
live = []
for p in sorted((ROOT / 'target' / 'live').glob('*/smoke-result.json')):
    row = json.loads(p.read_text())
    instance = p.parent
    for sub in ['logs/latest.log', 'smoke-result.json', 'runtime-properties.txt']:
        source = instance / sub
        if source.exists():
            dest = OUT / 'evidence' / instance.name / source.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
    row['font'] = 'Trusted local Windows Arial; not redistributed'
    row['full_exploit_tested'] = False
    live.append(row)
for row in static:
    row['live_status'] = {x['instance'].split('-', 1)[0]: ('passed' if x.get('pass') else 'failed') for x in live if x['instance'].split('-', 1)[1] == row['version']}
suites = []
for p in (ROOT / 'target' / 'surefire-reports').glob('TEST-*.xml'):
    attrs = ET.parse(p).getroot().attrib
    suites.append({k:attrs[k] for k in ['name','tests','failures','errors','skipped']})
report = {'artifact':jar.name,'sha256':hashlib.sha256(jar.read_bytes()).hexdigest(),'unit_tests':suites,
          'static_compatibility':static,'live_smoke':live,'native_versions':json.loads((ROOT/'native-versions.json').read_text()),
          'limits':['No arbitrary future-version guarantee','Full exploit never executed','Forge/NeoForge protect Minecraft font call sites, not other mods direct native calls','Hinting mitigation is not a complete native font parser fix','26.3 F2 screenshot not available via owned message input; runtime hook witnesses obtained','Earlier test iterations had harness failures; report describes final attempts']}
(OUT / 'test-report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
shutil.copyfile(ROOT / 'source-lock.json', OUT / 'source-lock.json')
(OUT / (jar.name + '.sha256')).write_text(report['sha256'] + '  ' + jar.name + '\n')
with zipfile.ZipFile(OUT / 'minecraft2shell-guard-1.0.0-source.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p in ROOT.rglob('*'):
        rel = p.relative_to(ROOT)
        if p.is_file() and rel.parts[0] not in ['target','dist','.git'] and '__pycache__' not in rel.parts:
            z.write(p, str(rel))
print('artifact',jar.name,'sha256',report['sha256'])
print('tests',suites)
print('live',[(x['instance'],x['pass']) for x in live])
