"""2026-12-06 (owner: 'find a strategy that beats 스와핑', R27). Overlay test: the 스와핑 pair (candidates 1 + 4, plain, Upbit KRW-BTC 50-day line) + ONE extra sleeve from a family not searched before,
all in the SAME account (seed 2,000,000 won, 1/5 of the account at entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn, rule D of capwdtrade.sim), 2024-01 .. 2026-11.
Families: LB = long while BTC is BELOW its 50-day line (bear flush), SU = short while BTC is ABOVE its 50-day line (blow-off top). Selection on exit months 2024-01 .. 2025-06 (train), judged on 2025-07 .. 2026-11 (test).
Every series is on the time grid of the existing loaders (RESEARCH_SERIES_MISALIGNED family): capcompound.raw / capproof.World / capproof1.eng are the golden-checked ones."""
import os, sys, itertools, collections, datetime as dt, pickle
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C, capwithdraw as WD, capwdtrade as T
import capmasters as M, capshort2 as S, capproof as P, capproof1 as P1

SEED = T.SEED
START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp()); C.START = START
SPLIT = (2025, 7)


def ctx():
    ad = M.daily_all(); perp = S.load_perp()
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    reg = {int(d): bool(k[d] > kma[d]) for d in k.index if not np.isnan(kma[d])}
    W = P.World(ad)
    for m, pc in W.coins.items():
        pc["up"] = np.array([reg.get(int(d), False) for d in pc["dd"]]); pc["dn"] = np.array([(not reg[int(d)]) if int(d) in reg else False for d in pc["dd"]])
    Pp = P1.prepare(perp); upcnt = collections.Counter(); dncnt = collections.Counter()
    for coin, (D, ft, fr) in perp.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x >= 0.05: upcnt[int(d)] += 1
            if x <= -0.05: dncnt[int(d)] += 1
    for coin, pc in Pp.items():
        pc["reg_up"] = np.array([reg.get(int(d), False) for d in pc["dd"]]); pc["upcnt"] = np.array([upcnt.get(int(d), 0) for d in pc["dd"]])
    return ad, W, Pp, reg


def lb(W, thr, trend, B, lim, ex):
    tr = []
    for m, p in W.coins.items():
        ent = (p["rsi"] < thr) & ~np.isnan(p["rsi"]) & p["dn"] & (p["cnt"] >= B)
        if trend != "none":
            ent = ent & (p["c"] > p["ma%d" % trend]) & ~np.isnan(p["ma%d" % trend])
        cand = np.flatnonzero(ent)
        if len(cand):
            for t in P.engine(p["dd"], p["o"], p["h"], p["l"], p["c"], p["cost"], cand, p["ex"][ex], lim):
                tr.append(dict(t, m=m, side="LB"))
    return tr


def su(Pp, thr, B, lim, stop):
    tr = []
    for coin, p in Pp.items():
        ent = (p["rsi"] > thr) & ~np.isnan(p["rsi"]); ok = p["reg_up"] & (p["upcnt"] >= B)
        tr += [dict(t, m=coin, side="SU") for t in P1.eng(p, ent, ok, lim, stop)]
    return tr


def evaluate(pair, extra):
    tr = sorted([x for x in pair + extra if x["t0"] >= START], key=lambda x: x["t0"])
    taken, log, total, pool, cash, ent, cl = T.sim(tr, "D")
    neg = sum(1 for v in log.values() if v[0] < 0)
    peak = SEED; mdd = 0.0
    for k, v in log.items():
        w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    tr_p = sum(v[0] for k, v in log.items() if k < SPLIT); te_p = sum(v[0] for k, v in log.items() if k >= SPLIT)
    n_ex = sum(1 for o in taken if o.get("side") in ("LB", "SU"))
    return dict(total=total, neg=neg, mdd=mdd, train=tr_p, test=te_p, n_extra=n_ex, taken=taken, log=log, ent=ent)


def main():
    ad, W, Pp, reg = ctx()
    pair = sorted(C.raw("U"), key=lambda x: x["t0"]); pair = [x for x in pair if x["t0"] >= START]
    base = evaluate(pair, [])
    print("BASE total %s 손실월 %d mdd %.1f%% train %s test %s" % (format(round(base["total"]), ","), base["neg"], 100 * base["mdd"], format(round(base["train"]), ","), format(round(base["test"]), ",")))
    rows = []
    for thr, trend, B, lim, ex in itertools.product((5, 10, 15, 20), ("none", 50), (6, 10, 15, 20), (4, 6, 8), ("ma5", "ma10")):
        e = lb(W, thr, trend, B, lim, ex)
        if len(e) < 10: continue
        r = evaluate(pair, e); rows.append(("LB", (thr, trend, B, lim, ex), len(e), r))
    for thr, B, lim, stop in itertools.product((95, 98), (6, 10, 15), (1, 2, 3), (None, 15)):
        e = su(Pp, thr, B, lim, stop)
        if len(e) < 10: continue
        r = evaluate(pair, e); rows.append(("SU", (thr, B, lim, stop), len(e), r))
    pickle.dump([(f, k, n, {a: b for a, b in r.items() if a not in ("taken", "log")}) for f, k, n, r in rows], open("/tmp/claude-0/ov/rows.pkl", "wb"))
    f = lambda v: format(round(v), "+,")
    for fam in ("LB", "SU"):
        rs = [x for x in rows if x[0] == fam]
        print("\n=== %s: %d configs. 학습기간(24-01~25-06) Δ 상위, 검증기간(25-07~26-11) Δ" % (fam, len(rs)))
        for fam_, key, n, r in sorted(rs, key=lambda x: -(x[3]["train"] - base["train"]))[:12]:
            print(key, "신호", n, "추가진입", r["n_extra"], "학습Δ", f(r["train"] - base["train"]), "검증Δ", f(r["test"] - base["test"]), "총Δ", f(r["total"] - base["total"]), "손실월", r["neg"], "mdd %.1f%%" % (100 * r["mdd"]))
        pos = sum(1 for x in rs if x[3]["train"] > base["train"] and x[3]["test"] > base["test"])
        print("학습·검증 둘 다 개선: %d / %d" % (pos, len(rs)))


if __name__ == "__main__":
    main()
