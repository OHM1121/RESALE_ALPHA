import sys, collections, random
import numpy as np
sys.argv = ["x"]
sys.path.insert(0, "/tmp/claude-0/ov")
exec(open("/tmp/claude-0/ov/perday.py").read().split("T26 = int(")[0])    # sim(), trades, pair, e6 (no output)
tr = sorted(pair + e6, key=lambda x: x["t0"])
r = sim(tr, 2000000, (2024, 1), 99)                                       # current rule: 5 slots, 1/5 per entry, no daily limit, 20 % + refill
keys = list(r["log"]); g = []
prev_acc = 2000000.0
for k in keys:
    P, acc, pool = r["log"][k][0], r["log"][k][1], r["log"][k][2]
    g.append((k, P / prev_acc if prev_acc else 0.0)); prev_acc = acc
print("월별 계좌 수익률 (월 손익 / 전월말 계좌):")
for k, v in g: print("  %d-%02d %+.2f%%" % (k[0], k[1], 100 * v))
gs = np.array([v for k, v in g if k >= (2024, 4)])
print("웜업 제외 %d개월: 평균 %+.2f%%/월, 중앙값 %+.2f%%, 최대 %+.2f%%, 최소 %+.2f%%, 기하평균 %+.2f%%, 이익 난 달 %d, 0인 달 %d" % (len(gs), 100*gs.mean(), 100*np.median(gs), 100*gs.max(), 100*gs.min(), 100*(np.exp(np.log1p(gs).mean())-1), (gs>0).sum(), (gs==0).sum()))
def mc(gs, start, wd, n=20000, block=3, cap=600, seed=1):
    rng = np.random.default_rng(seed); out1 = []; out2 = []
    L = len(gs)
    for _ in range(n):
        acc = start; pool = 0.0; t = 0; t1 = t2 = None
        while t < cap and t2 is None:
            i = rng.integers(0, L)
            for j in range(block):
                P = acc * gs[(i + j) % L]
                if P > 0: pool += wd * P; acc += (1 - wd) * P
                else:
                    back = min(pool, -P); acc += P + back; pool -= back
                t += 1
                tot = acc + pool
                if t1 is None and tot >= 100e6: t1 = t
                if t1 is not None and t2 is None and tot >= 1000e6: t2 = t; break
                if t >= cap: break
        out1.append(t1); out2.append(t2)
    return out1, out2
def pct(v, cap_label="20년+"):
    ok = [x for x in v if x is not None]
    if not ok: return "도달 못함"
    q = np.percentile(ok, [10, 50, 90])
    return "중앙 %.0f개월(%.1f년), 빠른 10%% %.0f개월, 느린 10%% %.0f개월, 못 도달 %.0f%%" % (q[1], q[1]/12, q[0], q[2], 100 * (len(v) - len(ok)) / len(v))
print("\n[시드 10,000,000원 -> 100,000,000원 -> 1,000,000,000원, 월 수익률을 표본에서 다시 뽑는 모의 20,000회]")
sc = {"전체 33개월 표본": gs, "가장 좋았던 달(2026-11) 뺀 표본": np.array([v for k, v in g if k >= (2024, 4) and k != (2026, 11)])}
for name, arr in sc.items():
    for wd in (0.20, 0.0):
        a, b = mc(arr, 10e6, wd)
        both = [None if (x is None or y is None) else y - x for x, y in zip(a, b)]
        print("%s, 월말 인출 %d%%: 1천만->1억 %s | 1억->10억 %s" % (name, int(100 * wd), pct(a), pct(both)))
# history: what the real path did
print("\n실제 경로(2024-01 시작, 시드 200만원의 5배 = 1천만원 환산): 36개월 뒤 총자산 %s원" % format(round(5 * r["total"]), ","))
tot = 0
for k in keys:
    t = 5 * (r["log"][k][1] + r["log"][k][2])
    if t >= 100e6 and tot == 0: tot = 1; print("  처음 1억 넘은 달:", k)
