"""M0: text-mode open()/read_text()/write_text() without encoding= (Windows cp949 risk, plan item 3-1). Args: dirs"""
import ast, sys, pathlib, collections
cnt = collections.Counter(); sites = []
for d in sys.argv[1:]:
    for f in sorted(pathlib.Path(d).rglob("*.py")):
        try: t = ast.parse(f.read_text(encoding="utf-8"))
        except Exception: continue
        for n in ast.walk(t):
            if not isinstance(n, ast.Call): continue
            fn = n.func; kw = {k.arg for k in n.keywords}
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if name == "open" and (isinstance(fn, ast.Name) or (isinstance(fn, ast.Attribute) and getattr(fn.value, "id", "") in ("io", "codecs", "os") and fn.value.id == "io")):
                mode = next((a.value for a in n.args[1:2] if isinstance(a, ast.Constant)), None) or next((k.value.value for k in n.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r")
                if "b" in str(mode) or "encoding" in kw: continue
                kind = "open"
            elif name in ("read_text", "write_text") and "encoding" not in kw: kind = name
            else: continue
            cnt[(f.name if len(sys.argv) > 2 else "all", kind)] += 1; sites.append((f.name, n.lineno, kind))
print("text-mode calls without encoding:", len(sites), "in", len({s[0] for s in sites}), "files")
for (k, kind), v in sorted(cnt.items(), key=lambda x: -x[1])[:15]: print(f"  {k} {kind} {v}")
