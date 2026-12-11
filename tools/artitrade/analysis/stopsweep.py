"""Hard-stop level sweep (owner 2026-12-11): replace the -15 % hard stop by -5/-6/-8/-10/-12 % of the buy price, or by ATR(14) x k (k = 2, 3, 4).
(a) coin real fills (MA 30m + MarketTrend; public 1-minute candles, cache of rulesim)  (b) coin reference-bar SHADOW trials (CLOSED, official 1-minute path stored in the export).
The stop is active until the position's own first-target sale; it fills at the stop price minus 0.1 % slippage and 0.05 % sell fee when a 1-minute low touches it (checked from the minute AFTER the buy minute).
Remaining quantity at that moment is sold, earlier real sales keep their ledger result. Hindsight bar replay, not the live engine.
Usage: ARTITRADE_LEDGER_ROOT=<export> CACHE=<dir> python3 stopsweep.py out.json
"""
import os, sys, json, time, random, sqlite3, urllib.request, urllib.parse, datetime as dt, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS
import rulesim as RS

ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger"); CS.ROOT = ROOT
CACHE = RS.CACHE; UTC = dt.timezone.utc
LEVELS = [("-5%", ("pct", 0.05)), ("-6%", ("pct", 0.06)), ("-8%", ("pct", 0.08)), ("-10%", ("pct", 0.10)), ("-12%", ("pct", 0.12)), ("-15% (now)", ("pct", 0.15)),
          ("ATRx2", ("atr", 2)), ("ATRx3", ("atr", 3)), ("ATRx4", ("atr", 4))]


def atr14(market, tf, t0):
    """Mean true range of the 14 completed bars of the position's frame before the buy (public candles)."""
    unit = {"5m": "minutes/5", "30m": "minutes/30", "60m": "minutes/60", "day": "days"}.get(tf)
    if not unit:
        return None
    key = os.path.join(CACHE, "atr_%s_%s_%d.json" % (market, tf, int(t0) // 60))
    if os.path.exists(key):
        return json.load(open(key))
    q = urllib.parse.urlencode({"market": market, "count": 17, "to": dt.datetime.fromtimestamp(t0, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
    data = None
    for _ in range(5):
        try:
            data = json.load(urllib.request.urlopen("https://api.upbit.com/v1/candles/" + unit + "?" + q, timeout=20)); break
        except Exception:
            time.sleep(1.0)
    time.sleep(0.12)
    out = None
    if data:
        bars = sorted(((r["candle_date_time_utc"], float(r["high_price"]), float(r["low_price"]), float(r["trade_price"])) for r in data))
        bars = [b for b in bars if dt.datetime.fromisoformat(b[0]).replace(tzinfo=UTC).timestamp() < t0 - 60][-15:]
        if len(bars) >= 15:
            trs = [max(bars[i][1] - bars[i][2], abs(bars[i][1] - bars[i - 1][3]), abs(bars[i][2] - bars[i - 1][3])) for i in range(1, 15)]
            out = sum(trs) / len(trs)
    json.dump(out, open(key, "w"))
    return out


def load_shadow():
    c = sqlite3.connect("file:" + os.path.join(ROOT, "coin/base/upbit_paper.sqlite3") + "?mode=ro&immutable=1", uri=True); c.row_factory = sqlite3.Row
    S = []
    for t in c.execute("select * from coin_shadow_trials where state='CLOSED'"):
        fills = [dict(f) for f in c.execute("select at,side,qty,price,fee_krw,realized_net_krw,reason from coin_shadow_fills where candidate_id=? order by at", (t["candidate_id"],))]
        buys = [f for f in fills if f["side"] == "BUY"]; sells = [f for f in fills if f["side"] == "SELL"]
        if not sells or not buys:
            continue
        ep = float(t["entry_price"]); q0 = float(t["entry_qty"]); t0 = CS.ts(t["entry_at"]); t1 = CS.ts(sells[-1]["at"])
        mins = []
        for r in c.execute("select minute_utc,high,low,closing from coin_shadow_trial_1m where candidate_id=? order by minute_utc", (t["candidate_id"],)):
            tm = CS.ts(r["minute_utc"])
            if t0 - 60 <= tm <= t1 + 60:
                mins.append((tm, float(r["high"]), float(r["low"]), float(r["closing"])))
        ss = [dict(t=CS.ts(f["at"]), qty=float(f["qty"]), price=float(f["price"]), net=float(f["realized_net_krw"] or 0), first=("1차 목표" in f["reason"])) for f in sells]
        S.append(dict(strat="SH", id=t["candidate_id"], market=t["market"], tf=t["tf"], entry=ep, q0=q0, efee=float(buys[0]["fee_krw"] or 0), t0=t0, t1=t1, mins=mins,
                      sells=ss, pnl=sum(s["net"] for s in ss), target=None))
    return S


def real_positions():
    P = RS.prep(CS.load())
    for p in P:
        p["mins"] = RS.minutes(p["market"], int(p["t0"]) - 60, int(p["t1"]) + 60)
        p["sells2"] = [dict(t=CS.ts(e["at"]), qty=float(e["qty"]), price=float(e["price"]), net=float(e["net_pnl"]), first=bool(p["target"] and float(e["price"]) >= p["target"] * 0.995)) for e in p["sells"]]
    for p in P:
        p["sells"] = p["sells2"]
    return P


def simulate(p, kind, v, atr):
    first = next((s["t"] for s in p["sells"] if s["first"]), None)
    lim = min(p["t1"], first) if first else p["t1"]
    if kind == "pct":
        stop = p["entry"] * (1 - v)
    else:
        if not atr:
            return None
        stop = p["entry"] - v * atr
        if stop <= 0:
            return None
    for m in p["mins"]:
        if m[0] <= p["t0"] + 60 or m[0] >= lim:
            continue
        if m[2] <= stop:
            sold = sum(s["qty"] for s in p["sells"] if s["t"] <= m[0]); rem = p["q0"] - sold
            if rem <= 1e-9:
                return None
            pre = sum(s["net"] for s in p["sells"] if s["t"] <= m[0])
            px = stop * (1 - RS.SLIP)
            cf = pre + rem * (px - p["entry"]) - RS.FEE * rem * px - p["efee"] * rem / p["q0"]
            return dict(t=m[0], cf=cf, first=first)
    return None


def boot(d, n=5000, seed=9):
    r = random.Random(seed); k = len(d); s = sorted(sum(d[r.randrange(k)] for _ in range(k)) for _ in range(n)); return [round(s[int(.025 * n)]), round(s[int(.975 * n)])]


def sweep(P, label):
    n = len(P); order = sorted(range(n), key=lambda i: P[i]["t0"]); rank = {i: k for k, i in enumerate(order)}; half = n // 2
    for p in P:
        p["atr"] = atr14(p["market"], p["tf"], p["t0"])
    out = dict(label=label, n=n, actual=round(sum(p["pnl"] for p in P)), tfs={tf: sum(p["tf"] == tf for p in P) for tf in sorted({p["tf"] for p in P})}, levels=[])
    for name, (kind, v) in LEVELS:
        d = [0.0] * n; ch = []; whip = []
        for i, p in enumerate(P):
            s = simulate(p, kind, v, p["atr"])
            if not s:
                continue
            delta = s["cf"] - p["pnl"]
            if abs(delta) < 1e-9:
                continue
            d[i] = delta; ch.append(i)
            if s["first"] and s["first"] > s["t"]:
                whip.append(i)
        pos = sorted((d[i] for i in ch if d[i] > 0), reverse=True); neg = sum(d[i] for i in ch if d[i] < 0)
        bytf = {}
        for tf in out["tfs"]:
            bytf[tf] = round(sum(d[i] for i in range(n) if P[i]["tf"] == tf))
        out["levels"].append(dict(level=name, changed=len(ch), avoided=round(sum(pos)), gave_up=round(-neg), net=round(sum(d)),
                                  first_half=round(sum(d[i] for i in range(n) if rank[i] < half)), second_half=round(sum(d[i] for i in range(n) if rank[i] >= half)),
                                  boot95=boot(d), whipsaw_n=len(whip), whipsaw_loss=round(sum(d[i] for i in whip)),
                                  net_wo_best1=round(sum(d) - (pos[0] if pos else 0)), net_wo_best2=round(sum(d) - sum(pos[:2])), by_tf=bytf))
    return out


if __name__ == "__main__":
    res = [sweep(real_positions(), "coin real fills (MA 30m + MarketTrend)")]
    sh = load_shadow()
    res.append(sweep(sh, "coin reference-bar SHADOW CLOSED"))
    json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
    for r in res:
        print(r["label"], "n", r["n"], "actual", r["actual"], r["tfs"])
        for l in r["levels"]:
            print("  ", l["level"], "chg", l["changed"], "avoid", l["avoided"], "gave", l["gave_up"], "net", l["net"], "h", l["first_half"], l["second_half"], "boot", l["boot95"], "whip", l["whipsaw_n"], l["whipsaw_loss"], "w/o1", l["net_wo_best1"], "w/o2", l["net_wo_best2"])
