"""2026-12-05 (owner: "when Upbit lost big, where was BTC versus its moving averages / indicators; the same for Bybit").
BTC state at every entry (1-hour closes of BTC, KRW-BTC from the public Upbit API as the proxy for BTCUSDT): close vs 1h MA20 / MA60 / MA120, vs daily MA20 / MA60 / MA120 (previous completed day), RSI14 (1h), change over 24 h.
Groups: Upbit coin positions of the ledger (loss = result <= -2 %), Bybit virtual-short trades (shadow jsonl: LONG leg / SHORT_SAME leg result per signal id).
Env: ARTITRADE_LEDGER_ROOT (export folder), ARTITRADE_ANALYSIS_WORK (candles), BTC_H1 / BTC_H1_OLD / BTC_D / BTC_D_OLD (json lists of [t, o, h, l, c]), SHADOW_JSONL.
Aggregates only; no ledger is copied into the repository."""
import os, sys, json, bisect, datetime as dt, statistics, collections
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = dt.timezone(dt.timedelta(hours=9))


def load_h1():
    rows = {}
    for key in ("BTC_H1_OLD", "BTC_H1"):
        f = os.environ.get(key)
        if f and os.path.exists(f):
            for r in json.load(open(f)):
                rows[int(r[0])] = [int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])]
    return [rows[k] for k in sorted(rows)]


def load_d():
    rows = {}
    for key in ("BTC_D_OLD", "BTC_D"):
        f = os.environ.get(key)
        if f and os.path.exists(f):
            for r in json.load(open(f)):
                t = int(dt.datetime.fromisoformat(r[0]).replace(tzinfo=KST).timestamp())
                rows[t] = [t, float(r[1]), float(r[2]), float(r[3]), float(r[4])]
    return [rows[k] for k in sorted(rows)]


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for a, b in zip(closes[-n - 1:-1], closes[-n:]):
        d = b - a
        gains += max(d, 0)
        losses += max(-d, 0)
    return 100.0 if losses == 0 else 100 - 100 / (1 + gains / losses)


class State:
    def __init__(self):
        self.h1 = load_h1()
        self.d = load_d()
        self.h1t = [r[0] for r in self.h1]
        self.dt_ = [r[0] for r in self.d]

    def at(self, t):
        i = bisect.bisect_right(self.h1t, t - 3600) - 1                   # last COMPLETED hour (open + 1 h <= t)
        j = bisect.bisect_right(self.dt_, t - 86400) - 1                  # last completed day
        if i < 130 or j < 120 - 1 + 0:
            return None
        c = [r[4] for r in self.h1[:i + 1]]
        dc = [r[4] for r in self.d[:j + 1]]
        px = c[-1]
        ma = lambda s, n: sum(s[-n:]) / n
        out = {"h1>ma20": px > ma(c, 20), "h1>ma60": px > ma(c, 60), "h1>ma120": px > ma(c, 120)}
        if len(dc) >= 120:
            out.update({"d>ma20": dc[-1] > ma(dc, 20), "d>ma60": dc[-1] > ma(dc, 60), "d>ma120": dc[-1] > ma(dc, 120)})
        r = rsi(c)
        out["rsi<40"] = r is not None and r < 40
        out["rsi>60"] = r is not None and r > 60
        out["24h<0"] = px < c[-25]
        out["24h<-2%"] = px / c[-25] - 1 < -0.02
        return out


def show(title, rows):
    print("==", title, "n", len(rows))
    if not rows:
        return
    keys = [k for k in rows[0] if all(k in r for r in rows)]
    print("   " + "  ".join("%s %d%%" % (k, round(100 * sum(1 for r in rows if r[k]) / len(rows))) for k in keys))


def upbit(st):
    import sim
    out = collections.defaultdict(list)
    for p in sim.P:
        s = st.at(p["entry_t"])
        if s is None:
            continue
        out["all"].append(s)
        out["ref" if p["src"] == "coin_ref" else p["src"]].append(s)
        out["LOSS<=-2%" if p["ret"] <= -2 else "WIN>0" if p["ret"] > 0 else "small loss"].append(s)
        if p["src"] == "coin_ref":
            out["ref LOSS<=-2%" if p["ret"] <= -2 else "ref WIN>0" if p["ret"] > 0 else "ref small loss"].append(s)
    for k in ("all", "ref", "coin_ma", "coin_trend", "LOSS<=-2%", "small loss", "WIN>0", "ref LOSS<=-2%", "ref small loss", "ref WIN>0"):
        show("Upbit " + k, out.get(k, []))


def bybit(st):
    f = os.environ.get("SHADOW_JSONL")
    if not f:
        return
    rows = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
    fill = {r["id"]: r for r in rows if r["ev"] == "fill"}
    res = collections.defaultdict(dict)
    for r in rows:
        if r["ev"] == "exit" and r["leg"] in ("LONG", "SHORT_SAME", "SHORT_MIRROR"):
            res[r["id"]][r["leg"]] = r["net_pct"]
    out = collections.defaultdict(list)
    for i, fr in fill.items():
        t = int(dt.datetime.fromisoformat(fr["at"]).timestamp())
        s = st.at(t)
        if s is None or "LONG" not in res[i]:
            continue
        out["all fills"].append(s)
        out["LONG lost" if res[i]["LONG"] <= 0 else "LONG won"].append(s)
        if "SHORT_SAME" in res[i]:
            out["SHORT_SAME lost" if res[i]["SHORT_SAME"] <= 0 else "SHORT_SAME won"].append(s)
    for k in ("all fills", "LONG won", "LONG lost", "SHORT_SAME won", "SHORT_SAME lost"):
        show("Bybit " + k, out.get(k, []))


if __name__ == "__main__":
    st = State()
    print("BTC 1h", len(st.h1), "daily", len(st.d))
    if os.environ.get("ARTITRADE_LEDGER_ROOT"):
        upbit(st)
    bybit(st)
