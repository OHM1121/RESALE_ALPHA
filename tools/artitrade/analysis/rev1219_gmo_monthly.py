import runpy, sys, collections
g = runpy.run_path("scripts/gmo_b.py", run_name="lib")
filt, account, MS = g["filt"], g["account"], g["MS"]
SEED = 3000000.0
for name, sel, K, ex, pr in (("수급A", (3.0, -2, -100, 3, 400, 0, None), 3, (None, 5, 0, 16), "mult"),
                             ("수급B", (3.0, -2, -100, 3, 400, 0, None), 2, (None, 8, 15, 10), "vr")):
    log = []; real, mon = account(filt(sel), K, ex, pr, log=log)
    by = collections.defaultdict(list)
    for xd, pnl, ret, amt in log: by[xd[:6]].append((pnl, ret))
    print(f"== {name}  (청산 월 기준; 시드 3,000,000원 복리)")
    print("월|거래|승률|평균수익률|수익금|누적시드")
    cum = SEED
    for m in MS:
        t = by.get(m, []); p = sum(x[0] for x in t); cum += p
        wr = f"{sum(x[1]>0 for x in t)/len(t)*100:.0f}%" if t else "-"; ar = f"{sum(x[1] for x in t)/len(t)*100:+.2f}%" if t else "-"
        print(f"{m[:4]}-{m[4:]}|{len(t)}|{wr}|{ar}|{p:+,.0f}|{cum:,.0f}")
    allt = [x for v in by.values() for x in v]
    print(f"합계|{len(allt)}|{sum(x[1]>0 for x in allt)/len(allt)*100:.0f}%|{sum(x[1] for x in allt)/len(allt)*100:+.2f}%|{real:+,.0f}|{SEED+real:,.0f}")
    print("worst trade", f"{min(x[1] for x in allt)*100:.1f}%", "best", f"{max(x[1] for x in allt)*100:.1f}%")
