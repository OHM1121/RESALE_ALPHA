"""precursor.py follow-up: (1) absolute probability of a big move by 'bars since the coin's last >= 2 % 5-min bar' (aftershock rule) and by number of such bars today, per third of the period; (2) the share of ALL big moves such a rule would catch;
(3) inside the 'hot coin' state: does any timing feature (volume jump, compression, spread proxy ...) raise the probability further? Reads precursor_quiet.pkl from ARTITRADE_ANALYSIS_WORK."""
import os
import numpy as np, pandas as pd
W = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
d = pd.read_pickle(os.path.join(W, "precursor_quiet.pkl"))
EV = {"10min>=2%": ((d["up_10"] >= 2) | (d["dn_10"] <= -2)), "30min>=3%": ((d["up_30"] >= 3) | (d["dn_30"] <= -3)), "60min>=4%": ((d["up_60"] >= 4) | (d["dn_60"] <= -4)), "30min>=2%": ((d["up_30"] >= 2) | (d["dn_30"] <= -2))}
bins = [0, 3, 6, 12, 24, 72, 288, 10 ** 9]
lab = ["3-5 bars (15-30 min) after a >=2% bar", "6-11 (30-60 min)", "12-23 (1-2 h)", "24-71 (2-6 h)", "72-287 (6-24 h)", ">=288 (none today)", "never"]
d["bs"] = pd.cut(d["bars_since_last_2pct_bar"].fillna(10 ** 8), bins, right=False, labels=lab)
print("Probability of a big move after a QUIET 3-bar window, by time since the coin's last >= 2 % 5-min bar (columns: first / second / third ten days)")
for ev, e in EV.items():
    print("== event %s (overall rate per third: %s)" % (ev, " ".join("%.2f%%" % (100 * e[d["period"] == k].mean()) for k in range(3))))
    for l in lab:
        m = d["bs"] == l
        if m.sum() < 500:
            continue
        print("   %-42s n=%7d  %s   share of all events caught %.0f%%" % (l, m.sum(), "  ".join("%5.1f%%" % (100 * e[m & (d["period"] == k)].mean()) for k in range(3)), 100 * (e & m).sum() / e.sum()))
print()
hot = d["bars_since_last_2pct_bar"] <= 23
print("HOT = a >=2%% 5-min bar within the last 2 h: %d of %d quiet windows (%.0f%%)" % (hot.sum(), len(d), 100 * hot.mean()))
for ev in ("30min>=3%", "60min>=4%"):
    e = EV[ev]
    print("== inside HOT, event %s, base %s" % (ev, " ".join("%.1f%%" % (100 * e[hot & (d["period"] == k)].mean()) for k in range(3))))
    res = []
    for n in [c for c in d.columns if c not in ("coin", "period", "quiet_range3", "bs", "bars_since_last_2pct_bar") and not c.startswith(("up_", "dn_"))]:
        L = []; Lb = []
        for k in range(3):
            m = hot & (d["period"] == k) & d[n].notna()
            x = d.loc[m, n].values; y = e[m].values
            if len(x) < 3000:
                L.append(np.nan); Lb.append(np.nan); continue
            b = y.mean()
            L.append(y[x >= np.quantile(x, 0.8)].mean() / b); Lb.append(y[x <= np.quantile(x, 0.2)].mean() / b)
        res.append((n, L, Lb))
    good = [(n, L, "TOP-fifth") for n, L, Lb in res if all(v >= 1.3 for v in L)] + [(n, Lb, "BOTTOM-fifth") for n, L, Lb in res if all(v >= 1.3 for v in Lb)]
    for n, L, s in sorted(good, key=lambda z: -min(z[1]))[:12]:
        print("   %-12s %-34s lifts %s" % (s, n, " ".join("%.2f" % v for v in L)))
    if not good:
        print("   no timing feature raises the probability >= 1.3x in all three thirds")
