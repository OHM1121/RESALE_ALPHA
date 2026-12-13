"""M0 inventory (read-only): android imports, callAttr, animation sites, view classes. Output: markdown on stdout."""
import re, sys, pathlib, collections
ROOT = pathlib.Path(__file__).resolve().parents[3] / "ARTITRADE_ANDROID/app/src/main"
JAVA = sorted((ROOT / "java").rglob("*.java"))
ANIM = re.compile(r"\b(ValueAnimator|ObjectAnimator|AnimatorSet|ViewPropertyAnimator|animate(?=\()|AlphaAnimation|TranslateAnimation|ScaleAnimation|RotateAnimation|AnimationSet|LayoutTransition|"
                  r"DecelerateInterpolator|AccelerateInterpolator|AccelerateDecelerateInterpolator|OvershootInterpolator|AnticipateInterpolator|BounceInterpolator|LinearInterpolator|PathInterpolator|CycleInterpolator|"
                  r"RippleDrawable|postInvalidateOnAnimation|postOnAnimation|Choreographer|invalidate\(\)\s*;\s*//\s*anim|animateLayoutChanges|setDuration|postDelayed)\b")
imports = collections.defaultdict(list); calls = collections.defaultdict(list); anims = []; views = []
lines_total = 0
for f in JAVA:
    rel = f.relative_to(ROOT.parents[2]).as_posix()
    txt = f.read_text(encoding="utf-8").splitlines(); lines_total += len(txt)
    for i, ln in enumerate(txt, 1):
        m = re.match(r"\s*import\s+((?:static\s+)?(?:android|androidx|java\.awt|dalvik|com\.chaquo|okhttp3)\.[\w.*]+);", ln)
        if m: imports[m.group(1)].append((rel, i))
        for c in re.finditer(r"callAttr\(\s*\"(\w+)\"", ln): calls[c.group(1)].append((rel, i))
        if not ln.lstrip().startswith("import "):
            for sym in dict.fromkeys(a.group(1) for a in ANIM.finditer(ln)): anims.append((rel, i, sym, ln.strip()[:90]))
        m = re.match(r"\s*(?:public |private |protected |static |final |abstract )*class\s+(\w+)\s+extends\s+(\w*View\w*|\w*Layout\w*|Drawable)\b", ln)
        if m: views.append((rel, i, m.group(1), m.group(2), any("void onDraw(" in t for t in txt)))
# callAttr with variable first arg
dyn = sum(1 for f in JAVA for ln in f.read_text(encoding="utf-8").splitlines() if re.search(r"callAttr\(\s*[A-Za-z_]", ln) and not re.search(r"callAttr\(\s*\"", ln))
print(f"# M0 자동 인벤토리 (tools/artitrade/exe_m0/inventory.py)\n\nJava 파일 {len(JAVA)}개, {lines_total:,}줄\n")
print(f"## 1. android.* import: 고유 {len(imports)}종 / 사용 파일 {len({r for v in imports.values() for r,_ in v})}개\n")
pk = collections.Counter(re.sub(r"\.[A-Z]\w*.*$", "", k.replace('static ','')) for k in imports)
print("패키지별: " + ", ".join(f"`{k}` {v}종" for k, v in pk.most_common()) + "\n")
print("| import | 파일 수 | 첫 위치 |\n|---|---|---|")
for k, v in sorted(imports.items(), key=lambda x: (-len({r for r,_ in x[1]}), x[0])):
    print(f"| `{k}` | {len({r for r,_ in v})} | {v[0][0].split('/')[-1]}:{v[0][1]} |")
print(f"\n## 2. callAttr: 이름 고정 호출 고유 {len(calls)}종 / 총 {sum(len(v) for v in calls.values())}곳 (변수 이름 호출 {dyn}곳 별도)\n\n| 이름 | 호출 수 | 위치(최대 4) |\n|---|---|---|")
for k, v in sorted(calls.items(), key=lambda x: (-len(x[1]), x[0])):
    print(f"| `{k}` | {len(v)} | " + ", ".join(f"{r.split('/')[-1][:-5]}:{l}" for r, l in v[:4]) + " |")
print(f"\n## 3. 애니메이션·타이밍 (심볼 {len(anims)}곳)\n\n| 파일:줄 | 심볼 | 코드 |\n|---|---|---|")
for r, l, s, t in anims: print(f"| {r.split('/')[-1][:-5]}:{l} | {s} | `{t.replace('|','/')}` |")
print(f"\n## 4. View/Layout/Drawable 상속 클래스 {len(views)}개 (onDraw 포함 파일 표시)\n\n| 클래스 | 부모 | 파일:줄 | 파일에 onDraw |\n|---|---|---|---|")
for r, l, n, p, d in views: print(f"| {n} | {p} | {r.split('/')[-1][:-5]}:{l} | {'예' if d else ''} |")
