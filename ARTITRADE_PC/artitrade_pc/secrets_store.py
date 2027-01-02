"""Broker keys at rest (plan 3-5): Windows DPAPI (CryptProtectData, bound to the Windows user), never plain text. Keys are typed again on the PC (not moved from the phone).
On a system without DPAPI the store refuses to save (no plain-text fallback); tests pass a memory backend."""
import ctypes, json, os, sys, pathlib
from . import paths
FIELDS = ("kiwoom_key", "kiwoom_secret", "upbit_access", "upbit_secret", "bybit_key", "bybit_secret")      # bybit: only the 실전 edition asks for it
class SecretsUnavailable(Exception): pass

class _Blob(ctypes.Structure): _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]
def _dpapi(data: bytes, protect: bool) -> bytes:
    if sys.platform != "win32": raise SecretsUnavailable("DPAPI is only available on Windows")
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data)); inb = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))); out = _Blob()
    f = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = f(ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(out)) if protect else f(ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(out))
    if not ok: raise SecretsUnavailable("DPAPI call failed")
    try: return ctypes.string_at(out.pbData, out.cbData)
    finally: kernel32.LocalFree(out.pbData)

class DpapiBackend:
    def __init__(self, path=None): self.path = pathlib.Path(path) if path else paths.data_root() / "secrets.dpapi"
    def load(self) -> dict:
        if not self.path.is_file(): return {}
        return json.loads(_dpapi(self.path.read_bytes(), False).decode("utf-8"))
    def save(self, d: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True); tmp = self.path.with_suffix(".tmp"); tmp.write_bytes(_dpapi(json.dumps(d).encode("utf-8"), True)); os.replace(tmp, self.path)

class MemoryBackend:
    def __init__(self): self.d = {}
    def load(self): return dict(self.d)
    def save(self, d): self.d = dict(d)

class Secrets:
    def __init__(self, backend=None): self.backend = backend or DpapiBackend()
    def get(self) -> dict:
        try: d = self.backend.load()
        except SecretsUnavailable: d = {}
        return {k: str(d.get(k, "")) for k in FIELDS}
    def set(self, **kw):
        d = self.get(); d.update({k: v for k, v in kw.items() if k in FIELDS}); self.backend.save(d)
    def has_kiwoom(self): g = self.get(); return bool(g["kiwoom_key"] and g["kiwoom_secret"])
    def has_upbit(self): g = self.get(); return bool(g["upbit_access"] and g["upbit_secret"])
