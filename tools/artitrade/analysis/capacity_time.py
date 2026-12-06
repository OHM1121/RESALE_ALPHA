import pickle, numpy as np
L = pickle.load(open("/tmp/claude-0/ov/cap_logs.pkl", "rb"))
def gseries(seed, key):
    rows = L[seed][key]; prev = seed; out = []
    for k, P, acc, pool in rows:
        if k >= (2024, 4): out.append(P / prev)
        prev = acc
    return np.array(out)
def mc_stage(gs, start, target, wd=0.20, n=20000, block=3, cap=1200, seed=1):
    rng = np.random.default_rng(seed); L_ = len(gs); res = []
    for _ in range(n):
        acc = start; pool = 0.0; t = 0; hit = None
        while t < cap and hit is None:
            i = rng.integers(0, L_)
            for j in range(block):
                P = acc * gs[(i + j) % L_]
                if P > 0: pool += wd * P; acc += (1 - wd) * P
                else: back = min(pool, -P); acc += P + back; pool -= back
                t += 1
                if acc + pool >= target: hit = t; break
                if t >= cap: break
        res.append(hit)
    return res
def fmt(v):
    ok = [x for x in v if x is not None]
    if not ok: return "도달 못함"
    q = np.percentile(ok, [10, 50, 90]); miss = 100 * (len(v) - len(ok)) / len(v)
    return "%.0f개월 (%.1f년), %.0f~%.0f개월, 못 도달 %.0f%%" % (q[1], q[1] / 12, q[0], q[2], miss)
print("월 평균 수익률(계좌 기준, 웜업 제외): 제한 없음 / 호가 제한+충격")
for s in (10e6, 30e6, 100e6, 300e6, 1000e6):
    a = gseries(s, "a"); c = gseries(s, "c"); print("  시드 %s원: %+.2f%% / %+.2f%% (기하평균 %+.2f%% / %+.2f%%)" % (format(round(s), ","), 100 * a.mean(), 100 * c.mean(), 100 * (np.exp(np.log1p(a).mean()) - 1), 100 * (np.exp(np.log1p(c).mean()) - 1)))
print()
base = gseries(10e6, "a")
r1 = mc_stage(base, 10e6, 100e6); r2 = mc_stage(base, 100e6, 1000e6)
print("제한 없음(이전 답): 1천만->1억 %s | 1억->10억 %s" % (fmt(r1), fmt(r2)))
g1 = gseries(30e6, "c"); g2 = gseries(300e6, "c")
r1 = mc_stage(g1, 10e6, 100e6); r2 = mc_stage(g2, 100e6, 1000e6)
print("호가 제한 + 충격 비용: 1천만->1억 (시드 30M 구간 수익률) %s | 1억->10억 (시드 300M 구간 수익률) %s" % (fmt(r1), fmt(r2)))
g2b = gseries(1000e6, "c"); r2b = mc_stage(g2b, 100e6, 1000e6)
print("   (1억->10억을 시드 10억 구간 수익률로 보면) %s" % fmt(r2b))
