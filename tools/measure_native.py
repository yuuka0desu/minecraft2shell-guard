"""Measure actual bundled FreeType DLLs; no font or exploit input is passed."""
import ctypes
import hashlib
import json
from prepare_live import ROOT, LIVE

rows = []
for instance in sorted(LIVE.glob('fabric-*')):
    paths = list((instance / 'natives').glob('*freetype*.dll'))
    for path in paths:
        dll = ctypes.CDLL(str(path))
        dll.FT_Init_FreeType.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        dll.FT_Init_FreeType.restype = ctypes.c_int
        dll.FT_Library_Version.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_int)] * 3
        dll.FT_Done_FreeType.argtypes = [ctypes.c_void_p]
        library = ctypes.c_void_p()
        if dll.FT_Init_FreeType(ctypes.byref(library)) != 0: raise RuntimeError('FT_Init_FreeType failed')
        try:
            major, minor, patch = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
            dll.FT_Library_Version(library, ctypes.byref(major), ctypes.byref(minor), ctypes.byref(patch))
            rows.append({'instance':instance.name,'dll':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'freetype':f'{major.value}.{minor.value}.{patch.value}'})
        finally: dll.FT_Done_FreeType(library)
(ROOT / 'native-versions.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
print(json.dumps(rows, indent=2))
