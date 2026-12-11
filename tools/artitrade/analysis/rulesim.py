"""Counterfactual: exit rules that use the "return to the buy price" moment (owner 2026-12-11), coin MA + MarketTrend.
Replaces the real exit of each position by the rule's exit (1-minute public Upbit candles, entry -> actual final exit) and
compares net P&L in won (same formula as the ledger: qty*(px-entry) - sell fee - entry fee share).
Rules (dip >= X % after the buy, then return = first later minute with high >= buy price, only before the first target):
  A  break-even stop after the return (sell all at buy price +0.1 % fees, minus 0.1 % slippage)
  B  sell 50 % at the buy price at the return, the other 50 % keeps the real exits
  C  sell everything at the buy price at the return
  D  after the return, sell all at the minute close (minus 0.1 % slippage) if the first target is not reached within N hours
Assumptions: sell fee 0.05 %, limit sells at the buy price fill when the minute high touches it, market-like exits pay 0.1 % slippage,
inside one minute the rule's exit is checked from the NEXT minute on (no look-ahead). Bar-based replay != the live engine (playbook pitfall 2).
Usage: ARTITRADE_LEDGER_ROOT=<restored export> CACHE=<dir> python3 rulesim.py out.json
"""
import os, sys, json, time, random, urllib.request, urllib.parse, datetime as dt, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS

ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger"); CS.ROOT = ROOT
CACHE = os.environ.get("CACHE", "/tmp/rulesim_cache"); os.makedirs(CACHE, exist_ok=True)
UTC = dt.timezone.utc
FEE = 0.0005; SLIP = 0.001


def minutes(market, start, end):
    """1-minute candles [start, end] epoch seconds -> sorted list of (t, high, low, close)."""
    key = os.path.join(CACHE, "%s_%d_%d.json" % (market, start // 60, end // 60))
    if os.path.exists(key):
        return json.load(open(key))
    out, to = {}, end + 60
    for _ in range(80):
        q = urllib.parse.urlencode({"market": market, "count": 200, "to": dt.datetime.fromtimestamp(to, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
        data = None
        for _t in range(5):
            try:
                data = json.load(urllib.request.urlopen("https://api.upbit.com/v1/candles/minutes/1?" + q, timeout=20)); break
            except Exception:
                time.sleep(1.0)
        time.sleep(0.12)
        if not data:
            break
        for r in data:
            t = int(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC).timestamp())
            out[t] = (t, float(r["high_price"]), float(r["low_price"]), float(r["trade_price"]))
        oldest = min(int(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC).timestamp()) for r in data)
        if oldest <= start:
            break
        to = oldest
    res = sorted(v for t, v in out.items() if start <= t <= end)
    json.dump(res, open(key, "w"))
    return res


def prep(P):
    for p in P:
        buys = [e for e in p["ex"] if e["side"] == "BUY"]
        p["q0"] = sum(float(e["qty"]) for e in buys)
        p["efee"] = sum(float(e.get("fees") or 0) for e in buys) if "fees" in buys[0] else 0.0
    return P


def cf_net(p, qty, px):
    return qty * (px - p["entry"]) - FEE * qty * px - p["efee"] * qty / p["q0"]


def simulate(p, X, rule, N=None):
    t0, t1 = p["t0"], p["t1"]
    mins = p["mins"]
    first_sale = next((ts_ for ts_, e in ((CS.ts(e["at"]), e) for e in p["sells"]) if p["target"] and float(e["price"]) >= p["target"] * 0.995), None)
    tlim = min(t1, first_sale) if first_sale else t1
    dip = next((i for i, m in enumerate(mins) if m[0] > t0 and m[2] <= p["entry"] * (1 - X)), None)
    if dip is None:
        return None
    ret = next((i for i in range(dip + 1, len(mins)) if mins[i][1] >= p["entry"]), None)
    if ret is None or mins[ret][0] >= tlim:
        return None
    tr = mins[ret][0]
    if rule == "C":
        return dict(t=tr, cf=cf_net(p, p["q0"], p["entry"]))
    if rule == "B":
        half = p["q0"] / 2
        return dict(t=tr, cf=cf_net(p, half, p["entry"]) + 0.5 * p["pnl"])  # other half: half of the real result
    if rule == "A":
        be = p["entry"] * 1.001
        for m in mins[ret + 1:]:
            if m[0] >= tlim:
                break
            if m[2] <= be:
                return dict(t=m[0], cf=cf_net(p, p["q0"], be * (1 - SLIP)))
        return None
    if rule == "D":
        deadline = tr + N * 3600
        if deadline >= tlim:
            return None
        px = next((m[3] for m in mins[ret + 1:] if m[0] >= deadline), None)
        if px is None:
            return None
        return dict(t=deadline, cf=cf_net(p, p["q0"], px * (1 - SLIP)))


def boot(deltas, n=5000, seed=3):
    r = random.Random(seed); k = len(deltas); s = []
    for _ in range(n):
        s.append(sum(deltas[r.randrange(k)] for _ in range(k)))
    s.sort(); return s[int(.025 * n)], s[int(.975 * n)]


def main(out):
    P = prep(CS.load())
    for p in P:
        p["mins"] = minutes(p["market"], int(p["t0"]) - 60, int(p["t1"]) + 60)
        p["first_target_time"] = next((CS.ts(e["at"]) for e in p["sells"] if p["target"] and float(e["price"]) >= p["target"] * 0.995), None)
    base = sum(p["pnl"] for p in P); half = len(P) // 2; order = sorted(range(len(P)), key=lambda i: P[i]["t0"]); rank = {i: k for k, i in enumerate(order)}
    res = dict(n=len(P), actual_total=round(base), rules=[])
    for X in (0.01, 0.02):
        for rule, N in (("A", None), ("B", None), ("C", None), ("D", 6), ("D", 12), ("D", 24)):
            deltas = [0.0] * len(P); changed = []; whip = []
            for i, p in enumerate(P):
                s = simulate(p, X, rule, N)
                if not s:
                    continue
                d = s["cf"] - p["pnl"]
                if abs(d) < 1e-9:
                    continue
                deltas[i] = d; changed.append(i)
                if p["first_target_time"] and p["first_target_time"] > s["t"]:
                    whip.append((i, d))
            pos = sum(deltas[i] for i in changed if deltas[i] > 0); neg = sum(deltas[i] for i in changed if deltas[i] < 0)
            h1 = sum(deltas[i] for i in range(len(P)) if rank[i] < half); h2 = sum(deltas[i] for i in range(len(P)) if rank[i] >= half)
            lo, hi = boot(deltas)
            res["rules"].append(dict(rule=rule + (str(N) if N else ""), X=X, changed=len(changed), avoided_loss=round(pos), gave_up=round(-neg), net=round(sum(deltas)),
                                     first_half=round(h1), second_half=round(h2), boot95=[round(lo), round(hi)], whipsaw_n=len(whip), whipsaw_loss=round(sum(d for i, d in whip)),
                                     cf_total=round(base + sum(deltas)), cases=[dict(id=P[i]["id"], market=P[i]["market"], strat=P[i]["strat"], actual=round(P[i]["pnl"]), delta=round(deltas[i])) for i in changed]))
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    return res


if __name__ == "__main__":
    r = main(sys.argv[1])
    print("actual", r["actual_total"], "n", r["n"])
    for x in r["rules"]:
        print(x["rule"], "X", x["X"], "changed", x["changed"], "avoided", x["avoided_loss"], "gave", x["gave_up"], "net", x["net"], "halves", x["first_half"], x["second_half"], "boot", x["boot95"], "whip", x["whipsaw_n"], x["whipsaw_loss"])
