"""Why do coin MA 30m 15-second limit orders expire, and can a structural change help? (owner 2026-12-11)
Diagnosis and counterfactuals on public Upbit trade ticks (no order-book history is stored for these orders: UNVERIFIED where the book rule decides).
Orders = `orders` of the coin MA wallet (BOUGHT / EXPIRED, 30m, after the 12-04 reset). Window = [created_at, created_at + 15 s].
A: limit = limit + k ticks / + p %, fills when any trade print at <= the new limit occurs in the window (fill price = that first print).
B: re-quote at 5 s / 10 s to min(last print, limit + N ticks) when still unfilled.
D: activity filter (prints in the 60 s before the order).
Usage: ARTITRADE_LEDGER_ROOT=<export> CACHE=<dir> python3 expiry.py out.json
"""
import os, sys, json, time, random, statistics as st, datetime as dt, urllib.request, urllib.parse, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS, rulesim as RS
ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger"); CS.ROOT = ROOT
CACHE = RS.CACHE; UTC = dt.timezone.utc; KST = dt.timezone(dt.timedelta(hours=9))


def api(url):
    for _ in range(5):
        try:
            return json.load(urllib.request.urlopen(url, timeout=20))
        except Exception:
            time.sleep(1.0)
    return None


def ticks(market, t0, before=60, after=20):
    """All trade prints in [t0 - before, t0 + after] (epoch seconds), oldest first."""
    key = os.path.join(CACHE, "tk_%s_%d.json" % (market, int(t0)))
    if os.path.exists(key):
        return json.load(open(key))
    end = t0 + after; today = dt.datetime.now(UTC).date()
    d = dt.datetime.fromtimestamp(end, UTC); days_ago = (today - d.date()).days
    out = {}; cursor = None; to = d.strftime("%H:%M:%S")
    for _ in range(40):
        q = {"market": market, "count": 500, "to": to, "days_ago": days_ago}
        if cursor:
            q["cursor"] = cursor
        data = api("https://api.upbit.com/v1/trades/ticks?" + urllib.parse.urlencode(q)); time.sleep(0.12)
        if not data:
            break
        for r in data:
            out[r["sequential_id"]] = (r["timestamp"] / 1000.0, float(r["trade_price"]), float(r["trade_volume"]), r["ask_bid"])
        oldest = min(r["timestamp"] for r in data) / 1000.0
        if oldest <= t0 - before or len(data) < 500:
            break
        cursor = min(r["sequential_id"] for r in data)
    res = sorted(v for v in out.values() if t0 - before <= v[0] <= end)
    json.dump(res, open(key, "w"))
    return res


def boot(d, n=5000, seed=6):
    r = random.Random(seed); k = len(d); s = sorted(sum(d[r.randrange(k)] for _ in range(k)) for _ in range(n)); return [round(s[int(.025 * n)]), round(s[int(.975 * n)])]


def main(out, since=None):
    m = CS.ro("coin/ma_epoch_v067/upbit_paper.sqlite3")
    P = {p["market"] + "|" + str(int(p["t0"]) // 90): p for p in __import__("holdsim").prep(CS.load()) if p["strat"] == "MA"}
    pos_by_market = collections.defaultdict(list)
    for p in P.values():
        pos_by_market[p["market"]].append(p)
    O = []
    for r in m.execute("select o.*, c.features from orders o join candidates c on c.id=o.id where o.tf='30m' order by o.created_at"):
        t = CS.ts(r["created_at"])
        if since is not None and t < since:
            continue
        try:
            tick = float(json.loads(r["features"]).get("tick_size") or 0)
        except Exception:
            tick = 0.0
        tk = ticks(r["market"], t)
        w = [x for x in tk if t <= x[0] <= t + 15]; pre = [x for x in tk if t - 60 <= x[0] < t]
        L = float(r["limit_price"]); tg = float(r["target"])
        pos = next((p for p in pos_by_market.get(r["market"], []) if abs(p["t0"] - t) < 120), None)
        O.append(dict(id=r["id"], market=r["market"], t=t, L=L, tg=tg, tick=tick, status=r["status"], w=w, pre=pre, pos_pnl=pos["pnl"] if pos else None, pos_inv=pos["invested"] if pos else None))
    return O


if __name__ == "__main__":
    O = main(sys.argv[1])
    print(len(O), collections.Counter(o["status"] for o in O), "no ticks", sum(1 for o in O if not o["w"] and not o["pre"]))
