"""Extract the hash-locked vendor core exactly like StrategyRuntimeBridge.prepareCore (read-only on the repo). Usage: extract_core.py <out_dir>"""
import sys, re, base64, gzip, zipfile, io, hashlib, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[3] / "ARTITRADE_ANDROID/app/src/main"
src = (ROOT / "java/com/artitrade/mobile/StrategyRuntimeBridge.java").read_text(encoding="utf-8")
def const(n): return re.search(r"\b" + n + r'\s*=\s*"?(\w+)"?', src).group(1)
core_sha, live_sha = const("CORE_SHA256"), const("LIVE_BRIDGE_SHA256")
def join(d, n): return re.sub(rb"\s+", b"", b"".join((ROOT / "assets" / d / f"part_{i:02d}.txt").read_bytes() for i in range(n)))  # n = PARTS constant (Java reads exactly n; extra files are ignored)  # Android Base64.DEFAULT ignores whitespace
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
z = base64.b64decode(join("strategy_v070", int(const("PARTS")))); got = hashlib.sha256(z).hexdigest()
print("core zip sha256", "OK" if got == core_sha else f"MISMATCH {got}"); assert got == core_sha
zipfile.ZipFile(io.BytesIO(z)).extractall(out)
b = gzip.decompress(base64.b64decode(join("live_bridge_v071", int(const("LIVE_BRIDGE_PARTS"))))); got = hashlib.sha256(b).hexdigest()
print("live bridge sha256", "OK" if got == live_sha else f"MISMATCH {got}"); assert got == live_sha
(out / "android_live_bridge.py").write_bytes(b)
print("files:", sum(1 for _ in out.rglob("*") if _.is_file()))
