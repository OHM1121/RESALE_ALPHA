"""2026-12-11: does adding more evidence to the five 'cheap' criteria help? Base = the five criteria with the ORIGINAL thresholds (set before any tuning),
K = 3 or 4 of 5, plus ONE extra condition at a time (AND). Train = entries before 2025-12-11, test = from 2025-12-11. Exit T1 8 % / X 5 %, stop none / 15 %.
Usage: cheap_extras.py <daily cache json> <out json>"""
import json, sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cheap_tune as ct, cheap_strategy as st


def main():
    raw = json.load(open(sys.argv[1])); data = {m: r for m, r in raw.items() if len(r) >= 800}; F = {m: ct.features(r) for m, r in data.items()}
    btc = {r[0]: i for i, r in enumerate(data["KRW-BTC"])}; bf = F["KRW-BTC"]; out = {}
    def btc_series(m, key):
        a = np.full(len(data[m]), np.nan)
        for i, r in enumerate(data[m]):
            j = btc.get(r[0])
            if j is not None: a[i] = bf[key][j]
        return a
    for m in F: F[m]["btc_f3"] = btc_series(m, "f3"); F[m]["btc_d5"] = btc_series(m, "d5")
    def base(f): return (f["f1"] >= .95).astype(int) + (f["f2"] <= .65) + (f["f3"] <= .70) + (f["f4"] <= .20) + ((f["f5v"] >= 2.5) & (f["f5r"] <= 30))
    extras = {"none": lambda f: True, "reversal candle (close in upper half of the day range)": lambda f: f["pos"] >= .5, "bullish close (close > open)": lambda f: f["bull"] == 1,
              "5-day fall <= -15 %": lambda f: f["d5"] <= -.15, "30-day high fall <= -30 %": lambda f: f["dd30"] <= -.30, "new 20-day low today": lambda f: f["low20"] == 1,
              "BTC itself below 0.80 x its 200-day mean": lambda f: f["btc_f3"] <= .80, "BTC 5-day fall <= -10 %": lambda f: f["btc_d5"] <= -.10}
    for stop in (None, 0.15):
        for K in (3, 4):
            for name, ex in extras.items():
                fn = lambda f, ex=ex, K=K: (base(f) >= K) & ex(f)
                a = ct.sim(data, F, fn, stop, hi=ct.SPLIT); b = ct.sim(data, F, fn, stop, lo=ct.SPLIT)
                out["stop%s|K%d|%s" % (stop, K, name)] = {"train": st.stats(a), "test": st.stats(b)}
    json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    for k, v in out.items():
        t, s = v["train"], v["test"]
        print(k, "| train", None if not t else (t["n"], t["net_won"]), "| test", None if not s else (s["n"], s["net_won"], s["win_pct"], s["minus_top1"]))


if __name__ == "__main__": main()
