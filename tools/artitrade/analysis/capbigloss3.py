"""Third part of capbigloss.py (diagnostic of the big losers: did BTC cross its 50-day line back during the hold, how far was BTC from the line at entry, event days). Needs bigloss_df.pkl from capbigloss.py. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
import numpy as np
import pandas as pd
import capmasters as M

df = pd.read_pickle("/tmp/claude-0/ana3y/bigloss_df.pkl")
ad = M.daily_all(); k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
df["gap"] = np.where(df["side"] == "롱", df["btc_dist"], -df["btc_dist"])


def hold_info(x):
    a = x["t0"] // 86400; b = x["t1"] // 86400
    ca = k.get(a); cb = k.get(b)
    mv = 100 * (cb / ca - 1) if ca and cb else np.nan
    flip = False
    for d in range(a, b + 1):
        if d in k.index and not np.isnan(kma[d]):
            up = k[d] > kma[d]
            if (x["side"] == "롱" and not up) or (x["side"] == "숏" and up):
                flip = True
    return pd.Series(dict(btc_move=mv, flip=flip, adverse=(-mv if x["side"] == "롱" else mv)))


df = pd.concat([df, df.apply(hold_info, axis=1)], axis=1)
for side in ("롱", "숏"):
    d = df[df["side"] == side]; b = d["r"] <= -6
    print("%s: big losers %d, BTC crossed back during the hold in %d (%.0f %%) vs %.0f %% of the other trades; adverse BTC move during the hold %+.1f %% vs %+.1f %%; BTC distance from the line at entry %.1f vs %.1f %%" % (
        side, b.sum(), d.loc[b, "flip"].sum(), 100 * d.loc[b, "flip"].mean(), 100 * d.loc[~b, "flip"].mean(), d.loc[b, "adverse"].mean(), d.loc[~b, "adverse"].mean(), d.loc[b, "gap"].mean(), d.loc[~b, "gap"].mean()))
big = df["r"] <= -6
ev = collections.Counter((x.side, x.t0 // 86400) for x in df[big].itertuples())
print("big losers on event days (>= 2 big losers of the same side on the same entry day): %d of %d, distinct entry days %d" % (sum(v for v in ev.values() if v >= 2), big.sum(), len(ev)))
