"""2026-12-06 (owner: 'after a BTC jump, at which point should altcoins be bought - set the BEST condition, not an optimised one').
Pre-registered entry conditions (chosen by meaning BEFORE looking at results, 14 in all), no parameter search:
  E0 immediately: the next bar's open after the trigger bar (BTC 24 h return first >= 5 %, 24 h cooldown);
  D3 / D6 / D12 / D24: the same, 3 / 6 / 12 / 24 hours later;
  BP1 / BP2 / BP3: wait until BTC falls 1 / 2 / 3 % from its highest close since the trigger (within 48 h, else no trade), enter at the next open;
  AP2 / AP4: each coin separately: wait until the coin falls 2 / 4 % from its highest close since the trigger (within 24 h, else that coin is not bought);
  CF6: confirmation: only coins that are up since the trigger close 6 h later, bought then;
  LAG: only coins whose own 24 h return at the trigger is below half of BTC's (laggards), bought immediately;
  STR: only coins whose own 24 h return at the trigger is >= BTC's (leaders), bought immediately.
Exit: 72 h after the entry (fixed), costs = research cost + 0.10 % exit slippage, top-50 gate of the program, equal weight over all coins that pass the condition, one event at a time. Two data sets: 1h candles of the 60 research coins from 2024-01, and 30m candles of the 101 coins from 2024-10 (survivorship of the second is larger). The 'best' is chosen by the ROBUST rule: the lowest of the mean-per-event results over the thirds of the events and over both data sets (the condition that never does badly), not by the highest mean.
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, json, glob, datetime as dt, statistics
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capmasters as M
import capbtcjump as J
import capbtcjump_month as H

HOLD_H = 72
NAMES = ["E0", "D3", "D6", "D12", "D24", "BP1", "BP2", "BP3", "AP2", "AP4", "CF6", "LAG", "STR"]


def load_1h():
    T0, n, arr = M.A.load(); coins = [m for m in arr if m != "KRW-BTC"]
    O = {m: np.where(arr[m]["has"] > 0, arr[m]["O"], np.nan) for m in coins}; C = {m: np.where(arr[m]["has"] > 0, arr[m]["C"], np.nan) for m in coins}
    cost = {m: float(arr[m]["cost"]) + 0.1 for m in coins}
    cb = np.where(arr["KRW-BTC"]["has"] > 0, arr["KRW-BTC"]["C"], np.nan)
    return dict(T0=T0, step=3600, b=1, n=n, O=O, C=C, cost=cost, cb=cb, rk=H.ranks(), start=0)


def load_30m():
    T0, n, cb, O, C, cost = J.load()
    return dict(T0=T0, step=1800, b=2, n=n, O=O, C=C, cost={m: c + 0.1 for m, c in cost.items()}, cb=cb, rk=J.B.load_ranks(), start=int(dt.datetime(2024, 10, 20, tzinfo=dt.timezone.utc).timestamp()))


def run(D):
    b = D["b"]; n = D["n"]; cb = D["cb"]; coins = list(D["O"]); hold = HOLD_H * b
    w24 = 24 * b; r24 = np.full(n, np.nan); r24[w24:] = cb[w24:] / cb[:-w24] - 1
    eps = []; last = -10 ** 9
    for i in np.flatnonzero(np.nan_to_num(r24, nan=-1) >= 0.05):
        if i - last > w24: eps.append(int(i))
        last = int(i)
    res = {nm: [] for nm in NAMES}; busy = -1
    for k in eps:
        if k <= busy or k + hold + 60 * b >= n or k < 400 or D["T0"] + k * D["step"] < D["start"]: continue
        day = (D["T0"] + k * D["step"]) // 86400 - 1; pool = []
        for m in coins:
            try: r_ = D["rk"].at[day, m]
            except KeyError: continue
            if r_ <= 50 and np.isfinite(D["C"][m][k]): pool.append(m)
        if len(pool) < 5: continue
        C = D["C"]; O = D["O"]
        # post-trigger BTC high / pullback entry bars
        hb = np.maximum.accumulate(cb[k:k + 48 * b + 1]); pull = {}
        for nm, p in (("BP1", .01), ("BP2", .02), ("BP3", .03)):
            idx = np.flatnonzero(cb[k + 1:k + 48 * b + 1] <= hb[1:48 * b + 1] * (1 - p))
            pull[nm] = int(k + 1 + idx[0]) if len(idx) else None
        def trade(m, e):
            if e is None or e + 1 + hold >= n: return None
            a, x = O[m][e + 1], C[m][e + hold]
            return 100 * (x / a - 1) - D["cost"][m] if np.isfinite(a) and np.isfinite(x) else None
        out = {nm: [] for nm in NAMES}
        for m in pool:
            r_btc = r24[k]; r_own = C[m][k] / C[m][k - w24] - 1 if np.isfinite(C[m][k - w24]) else np.nan
            for nm, e in (("E0", k), ("D3", k + 3 * b), ("D6", k + 6 * b), ("D12", k + 12 * b), ("D24", k + 24 * b), ("BP1", pull["BP1"]), ("BP2", pull["BP2"]), ("BP3", pull["BP3"])):
                v = trade(m, e if e is None else e)
                if v is not None: out[nm].append(v)
            for nm, p in (("AP2", .02), ("AP4", .04)):
                seg = C[m][k:k + 24 * b + 1]
                if np.isfinite(seg).all():
                    hh = np.maximum.accumulate(seg); idx = np.flatnonzero(seg[1:] <= hh[1:] * (1 - p))
                    if len(idx):
                        v = trade(m, int(k + 1 + idx[0]))
                        if v is not None: out[nm].append(v)
            e6 = k + 6 * b
            if np.isfinite(C[m][e6]) and C[m][e6] > C[m][k]:
                v = trade(m, e6)
                if v is not None: out["CF6"].append(v)
            if np.isfinite(r_own):
                if r_own < 0.5 * r_btc:
                    v = trade(m, k)
                    if v is not None: out["LAG"].append(v)
                if r_own >= r_btc:
                    v = trade(m, k)
                    if v is not None: out["STR"].append(v)
        for nm in NAMES:
            if out[nm]: res[nm].append((D["T0"] + k * D["step"], float(np.mean(out[nm])), len(out[nm])))
        busy = k + hold + 1
    return res


def thirds(ev):
    k = len(ev)
    return [statistics.mean(v for _, v, _ in ev[i * k // 3:(i + 1) * k // 3]) for i in range(3)] if k >= 3 else [float("nan")] * 3


def main():
    out = {}
    for label, D in (("1시간봉·연구 코인 60개 (2024-01~)", load_1h()), ("30분봉·코인 101개 (2024-10~)", load_30m())):
        out[label] = run(D)
    labels = list(out)
    print("BTC 24시간 +5%% 급등 뒤 알트 진입 시점·조건별 결과 (진입 후 72시간 보유, 비용 포함, 조건을 통과한 코인 동일 비중)\n")
    rows = []
    for nm in NAMES:
        r = [nm]; mins = []
        for lab in labels:
            ev = out[lab][nm]
            if len(ev) < 6:
                r += ["-"] * 4; mins.append(float("nan")); continue
            th = thirds(ev); mn = statistics.mean(v for _, v, _ in ev); trd = sum(c for _, _, c in ev)
            r += ["%d번/%d건" % (len(ev), trd), "%+.2f%%" % mn, "%d/%d" % (sum(1 for _, v, _ in ev if v > 0), len(ev)), " / ".join("%+.1f" % t for t in th)]; mins += th
        rows.append((min(mins) if mins and not any(np.isnan(mins)) else float("nan"), r))
    print("| 조건 | 60코인: 사건/거래 | 평균 | 플러스 사건 | 3구간 | 101코인: 사건/거래 | 평균 | 플러스 사건 | 3구간 | 가장 나쁜 구간 |\n|---|---|---|---|---|---|---|---|---|---|")
    for mn, r in rows:
        print("| " + " | ".join(r) + " | %s |" % ("%+.2f%%" % mn if mn == mn else "-"))
    best = sorted([x for x in rows if x[0] == x[0]], key=lambda x: -x[0])
    print("\n가장 나쁜 구간이 가장 덜 나쁜 순: " + ", ".join("%s(%+.2f%%)" % (r[0], mn) for mn, r in best[:6]))


if __name__ == "__main__":
    main()
