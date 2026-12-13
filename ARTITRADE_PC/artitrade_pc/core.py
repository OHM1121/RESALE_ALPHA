"""Prepare the hash-locked vendor core exactly like StrategyRuntimeBridge.prepareCore (the vendor files are never modified).
Constants are read from the Java source in a checkout; the exe bundles them in core_constants.json (written by the build)."""
import base64, gzip, hashlib, io, json, re, zipfile, pathlib
from . import paths

def _constants():
    cj = paths.assets_dir() / "core_constants.json"
    if cj.is_file(): return json.loads(cj.read_text(encoding="utf-8"))
    src = (paths.assets_dir().parent / "java/com/artitrade/mobile/StrategyRuntimeBridge.java").read_text(encoding="utf-8")
    g = lambda n: re.search(r"\b" + n + r'\s*=\s*"?(\w+)"?', src).group(1)
    return {"PARTS": int(g("PARTS")), "LIVE_BRIDGE_PARTS": int(g("LIVE_BRIDGE_PARTS")), "CORE_SHA256": g("CORE_SHA256"), "LIVE_BRIDGE_SHA256": g("LIVE_BRIDGE_SHA256")}

def _join(d, n):  # Android Base64.DEFAULT ignores whitespace; Java reads exactly n parts
    return re.sub(rb"\s+", b"", b"".join((paths.assets_dir() / d / f"part_{i:02d}.txt").read_bytes() for i in range(n)))

def prepare_core() -> pathlib.Path:
    k = _constants(); out = paths.core_dir(); marker = out / ".core_sha256"
    zipb = base64.b64decode(_join("strategy_v070", k["PARTS"]))
    if hashlib.sha256(zipb).hexdigest() != k["CORE_SHA256"]: raise SecurityException("strategy core digest mismatch")
    live = gzip.decompress(base64.b64decode(_join("live_bridge_v071", k["LIVE_BRIDGE_PARTS"])))
    if hashlib.sha256(live).hexdigest() != k["LIVE_BRIDGE_SHA256"]: raise SecurityException("v0.7.1 live bridge digest mismatch")
    if not (marker.is_file() and (out / "android_live_bridge.py").is_file() and marker.read_text(encoding="ascii").strip() == k["CORE_SHA256"]):
        import shutil; shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(zipb)) as z:
            root = out.resolve()
            for m in z.namelist():
                if not (out / m).resolve().is_relative_to(root): raise SecurityException("invalid strategy zip path")
            z.extractall(out)
        marker.write_text(k["CORE_SHA256"], encoding="ascii")
    (out / "android_live_bridge.py").write_bytes(live)    # overlay, like applyLiveBridgeOverlay (rewritten every start)
    return out

class SecurityException(Exception): pass
