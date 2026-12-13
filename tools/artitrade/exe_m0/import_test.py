"""M0: import every module in app/src/main/python on PC CPython (one fresh interpreter per module). Usage: import_test.py [python-exe]"""
import sys, subprocess, pathlib, re, json, concurrent.futures as cf
PY = pathlib.Path(__file__).resolve().parents[3] / "ARTITRADE_ANDROID/app/src/main/python"
exe = sys.argv[1] if len(sys.argv) > 1 else sys.executable
core = sys.argv[2] if len(sys.argv) > 2 else None
def one(p):
    name = p.stem
    code = f"import sys;sys.dont_write_bytecode=True;sys.path.insert(0,{str(PY)!r});" + (f"sys.path.insert(0,{core!r});" if core else "") + f"import importlib;importlib.import_module({name!r})"
    try:
        r = subprocess.run([exe, "-c", code], capture_output=True, text=True, timeout=60, cwd="/")
        err = r.stderr.strip().splitlines()[-1][:160] if r.returncode else ""
        return name, r.returncode == 0, err
    except subprocess.TimeoutExpired:
        return name, False, "TIMEOUT 60s"
mods = sorted(PY.glob("*.py"))
with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(one, mods))
ok = [n for n, g, _ in res if g]; bad = [(n, e) for n, g, e in res if not g]
ver = subprocess.run([exe, "-c", "import sys;print(sys.version.split()[0])"], capture_output=True, text=True).stdout.strip()
vers = [n for n, _, _ in res if re.search(r"_v\d+", n)]
print(f"python {ver}: {len(ok)}/{len(res)} import OK (버전 접미사 모듈 {len(vers)}개 중 OK {len([n for n in vers if n in ok])}개)")
for n, e in bad: print(f"FAIL {n}: {e}")
