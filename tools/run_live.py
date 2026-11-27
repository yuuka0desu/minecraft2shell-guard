"""Owned window station GUI smoke; never starts a client on the interactive desktop."""
import importlib.util
import json
import pathlib
import sys
import subprocess
import time
from collect_versions import ROOT

# Reuse the audited local controller read-only, never modify its source.
CONTROLLER = pathlib.Path(__file__).with_name('window_station.py')
spec = importlib.util.spec_from_file_location('guard_window_station', CONTROLLER)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def run(instance_name):
    instance = ROOT / 'target' / 'live' / instance_name
    argv = json.loads((instance / 'launch.json').read_text())
    station = module.WindowStation(instance)
    report = {'instance': instance_name, 'station': station.station_name, 'main_clip_before': station.before_clip, 'pass': False}
    try:
        report['pid'] = station.spawn(argv)
        report['window'] = station.wait_window(timeout=180)
        deadline = time.monotonic() + 180
        log = instance / 'logs' / 'latest.log'
        while time.monotonic() < deadline:
            text = log.read_text(encoding='utf-8', errors='replace') if log.exists() else ''
            exported = [p for p in (instance / '.mixin.out' / 'class').rglob('*.class') if b'm2sguard$executed' in p.read_bytes()] if (instance / '.mixin.out' / 'class').exists() else []
            # stderr may not enter Log4j. Exported bytecode proves installation; font reload log proves processing.
            installed = any(b'm2sguard$executed' in p.read_bytes() for p in exported)
            reloaded = 'Reloading ResourceManager:' in text and 'guard-smoke' in text
            if installed and reloaded and ('OpenAL initialized' in text or 'Sound engine started' in text or 'Created:' in text):
                report['pass'] = True
                report['exported'] = [str(p) for p in exported]
                jcmd = str(pathlib.Path(argv[0]).with_name('jcmd.exe'))
                props = subprocess.run([jcmd, str(report['pid']), 'VM.system_properties'], capture_output=True, text=True, timeout=30)
                (instance / 'runtime-properties.txt').write_text(props.stdout, encoding='utf-8')
                report['runtime_witness'] = [line for line in props.stdout.splitlines() if line.startswith('m2sguard.executed.')]
                report['pass'] = bool(report['runtime_witness'])
                if not report['pass']: raise RuntimeError('Hooks installed but no executed protected path')
                break
            if not station.alive(): raise RuntimeError('Client exited during smoke')
            time.sleep(1)
        if not report['pass']: raise TimeoutError('No verified protected font reload')
        # Wait for the loading overlay fade before capturing the GUI.
        time.sleep(3)
        station.wait_window(timeout=30) # SDL/NeoForge can replace the early-loading window.
        previous_shots = set((instance / 'screenshots').glob('*.png')) if (instance / 'screenshots').exists() else set()
        station.key(0x71, 0x3c) # F2: screenshot emitted by the owned game, not a desktop capture.
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            shots = list(set((instance / 'screenshots').glob('*.png')) - previous_shots) if (instance / 'screenshots').exists() else []
            if shots:
                report['screenshots'] = [str(p) for p in shots]
                break
            time.sleep(1)
        report['actions'] = station.actions
    except Exception as error:
        report['pass'] = False
        report['error'] = repr(error)
    finally:
        report['cleanup'] = station.close()
        (instance / 'smoke-result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return report['pass']

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    result = [run(n) for n in sys.argv[1:]]
    if not all(result): raise SystemExit(1)
