"""2026-12-12 (owner: apply the best coin-MA result to the app). The research gate used 5-minute data the app does not keep for 30m / 60m / day MA scans, so the same conditions are recomputed from what the app DOES have
(`ma_v061_coin_runtime._HISTORY`): BTC daily closes (50-day mean), BTC 60-minute closes (24 h return), the coin's own 60-minute bars (mean (high-low)/close of the last 24 bars) and the frame's own lookback low.
Per MA replay entry: breg (BTC last completed daily close / its 50-day mean - 1), b24h, rng24h, lbdist, and the net return of the exit actually implemented in the app (`impl`: time stop 24 h before the first target,
rest stopped at entry +3 % after the first target, first sale 30 %). Usage: ma_gate_features.py <entries.json> <candle dir> <out json>"""
import json, sys, os, numpy as np, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario_study as ss, mt_stops as ms, mt_features as mf

EX = {"impl": (.15, 24, "plus3", .30, 1.0), "v1": (.15, 24, "plus3", .15, 1.0)}


def hourly(t, H, L, C):
    h = t // 3600; u, idx = np.unique(h, return_index=True); n = len(u)
    Hh = np.maximum.reduceat(H, idx); Lh = np.minimum.reduceat(L, idx); Ch = C[np.r_[idx[1:] - 1, len(t) - 1]]
    return u, Hh, Lh, Ch


def work(args):
    src, ents = args; cache = {}; hc = {}; out = []
    bt = mf.loadfull(os.path.join(src, "5m", "KRW-BTC.csv")); bu, _, _, bch = hourly(bt[0], bt[2], bt[3], bt[4])
    bdu, bdc, bma, _, _ = mf.btc_daily(src)
    for e in ents:
        m = e["market"]
        if m not in cache: cache[m] = mf.loadfull(os.path.join(src, "5m", m + ".csv")); hc[m] = hourly(cache[m][0], cache[m][2], cache[m][3], cache[m][4])
        t, O, H, L, C, V = cache[m]; i0 = int(np.searchsorted(t, e["entry_epoch"])); kind, frame, entry = e["strategy"], e["frame"], e["entry"]; hold = ss.HOLD[kind][frame]
        if i0 < 300 or i0 >= len(t) - 12 or i0 + int(hold * 12) >= len(t): continue
        M = {"30m": 30, "60m": 60, "day": 1440}[frame]; nb = 50; w = nb * M // 5; lb = None
        if i0 >= w:
            cand = L[i0 - w:i0].min(); lb = cand if cand <= entry else None
        n = i0 + int(hold * 12) + 2
        res = {k: ms.sim3(H[:n].tolist(), L[:n].tolist(), C[:n].tolist(), t[:n].tolist(), i0, entry, frame, kind, hold, lb, M, *v) for k, v in EX.items()}
        hu, Hh, Lh, Ch = hc[m]; hnow = int(t[i0] // 3600); k = int(np.searchsorted(hu, hnow)) - 1          # last COMPLETED hourly bar
        rng = float(np.mean((Hh[k - 23:k + 1] - Lh[k - 23:k + 1]) / Ch[k - 23:k + 1])) if k >= 24 else np.nan
        j = int(np.searchsorted(bu, hnow)) - 1; b24 = float(bch[j] / bch[j - 24] - 1) if j >= 24 else np.nan
        d = int(t[i0] // 86400); bi = int(np.searchsorted(bdu, d)) - 1; breg = float(bdc[bi] / bma[bi] - 1) if bi >= 1 and not np.isnan(bma[bi]) else np.nan
        out.append({"t": int(e["entry_epoch"]), "m": m, "frame": frame, "lbdist": (entry - lb) / entry if lb else 0.15, "breg": breg, "b24h": b24, "rng24h": rng, "res": res})
    return out


def main():
    ents = [e for e in json.load(open(sys.argv[1])) if e["strategy"] == "MA"]
    with mp.Pool(4) as p: parts = p.map(work, [(sys.argv[2], ents[i::4]) for i in range(4)])
    rows = [r for part in parts for r in part]; json.dump(rows, open(sys.argv[3], "w")); print(len(rows))


if __name__ == "__main__": main()
