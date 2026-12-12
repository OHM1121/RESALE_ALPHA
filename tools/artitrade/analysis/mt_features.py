"""2026-12-12 (owner: make coin MarketTrend net-positive, free hand). Per-entry features (known at the entry) + outcomes of the 3,489 replay entries under several exits, then a threshold search on TRAIN (entries before 2025-12-11)
judged on TEST. Features: stop distance of the lookback-low stop, drawdown / returns before the entry, volume surge, volatility, BTC regime, hour. Usage: mt_features.py <entries.json> <candle dir> <out parquet-like json>"""
import json, sys, os, bisect, numpy as np, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario_study as ss, mt_stops as ms

def loadfull(path):
    import csv
    z = sorted((int(float(r[0])), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[6])) for r in csv.reader(open(path)))
    a = np.array(z); return a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5]


def btc_daily(src):
    t, o, h, l, c, v = loadfull(os.path.join(src, "5m", "KRW-BTC.csv")); day = t // 86400; u, idx = np.unique(day, return_index=True)
    last = np.r_[idx[1:] - 1, len(t) - 1]; dc = c[last]; ma50 = np.array([dc[max(0, i - 49):i + 1].mean() if i >= 49 else np.nan for i in range(len(dc))]); return u, dc, ma50, t, c


EXITS = {"base": (.15, None, "plus1", .30, 1.0), "v1": (.15, 24, "plus3", .15, 1.0), "v1s10": (.10, 24, "plus3", .15, 1.0), "all12": (.15, 12, "plus3", 1.0, 1.0), "all24": (.15, 24, "plus3", 1.0, 1.0), "all48": (.15, 48, "plus3", 1.0, 1.0), "all24s10": (.10, 24, "plus3", 1.0, 1.0), "f50_24": (.15, 24, "plus3", .5, 1.0), "all96": (.15, 96, "plus3", 1.0, 1.0)}


def work(args):
    src, ents = args; cache = {}; out = []; bu, bdc, bma, bt, bc = btc_daily(src)
    for e in ents:
        m = e["market"]
        if m not in cache: cache[m] = loadfull(os.path.join(src, "5m", m + ".csv"))
        t, O, H, L, C, V = cache[m]; i0 = int(np.searchsorted(t, e["entry_epoch"]))
        kind, frame, entry = e["strategy"], e["frame"], e["entry"]; hold = ss.HOLD[kind][frame]
        if i0 < 300 or i0 >= len(t) - 12 or i0 + int(hold * 12) >= len(t): continue
        M = {"30m": 30, "60m": 60, "day": 1440}[frame]; nb = 50 if kind == "MA" else {"30m": 200, "60m": 90, "day": 90}[frame]; w = nb * M // 5; lb = None
        if i0 >= w:
            cand = L[i0 - w:i0].min(); lb = cand if cand <= entry else None
        res = {k: ms.sim3(H.tolist(), L.tolist(), C.tolist(), t.tolist(), i0, entry, frame, kind, hold, lb, M, *v) for k, v in EXITS.items()} if False else None
        Hl, Ll, Cl, tl = H[:i0 + int(hold * 12) + 2].tolist(), L[:i0 + int(hold * 12) + 2].tolist(), C[:i0 + int(hold * 12) + 2].tolist(), t[:i0 + int(hold * 12) + 2].tolist()
        res = {k: ms.sim3(Hl, Ll, Cl, tl, i0, entry, frame, kind, hold, lb, M, *v) for k, v in EXITS.items()}
        c0 = C[i0 - 1]; hi24 = H[i0 - 288:i0].max(); hi72 = H[i0 - 864:i0].max() if i0 >= 864 else H[:i0].max()
        atr = float(np.mean((H[i0 - 288:i0] - L[i0 - 288:i0]) / C[i0 - 288:i0])); vv = V[i0 - 12:i0].sum() / 12 / max(1.0, V[i0 - 288:i0].mean())
        d = int(t[i0] // 86400); bi = int(np.searchsorted(bu, d)) - 1; breg = (bdc[bi] / bma[bi] - 1) if bi >= 1 and not np.isnan(bma[bi]) else np.nan
        j = int(np.searchsorted(bt, t[i0])); b24 = bc[j - 1] / bc[j - 1 - 288] - 1 if j > 300 else np.nan
        out.append({"t": int(e["entry_epoch"]), "m": m, "frame": frame, "lbdist": (entry - lb) / entry if lb else 0.15, "dd24": c0 / hi24 - 1, "dd72": c0 / hi72 - 1, "ret1h": c0 / C[i0 - 13] - 1, "ret4h": c0 / C[i0 - 49] - 1, "ret24h": c0 / C[i0 - 289] - 1,
                    "atr": atr, "volsurge": float(vv), "breg": float(breg), "b24": float(b24), "hour": int(((t[i0] + 32400) // 3600) % 24), "res": res})
    return out


def main():
    STRAT = sys.argv[4] if len(sys.argv) > 4 else "MT"; ents = [e for e in json.load(open(sys.argv[1])) if e["strategy"] == STRAT]; src = sys.argv[2]
    with mp.Pool(4) as p: parts = p.map(work, [(src, ents[i::4]) for i in range(4)])
    rows = [r for part in parts for r in part]; json.dump(rows, open(sys.argv[3], "w")); print(len(rows))


if __name__ == "__main__": main()
