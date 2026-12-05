"""2026-12-05 (owner: 'BTC crashed yesterday - why did the SHORT strategies lose?'): the virtual-short ledger of the 12-05 15:18 export (coin/short_ref/short_paper.sqlite3: entries 12-04 23:35 .. 12-05 14:55) against BTC's path, per rule, per symbol, per entry hour.
Env ARTITRADE_SHORT_DB (default the 12-05 15:18 export), BTC hourly candles from the 2-year dir."""
import os, sys, json, sqlite3, statistics, collections, bisect, datetime as dt
KST = dt.timezone(dt.timedelta(hours=9))
DB = os.environ.get("ARTITRADE_SHORT_DB", "/tmp/exp1205/restored2/coin/short_ref/short_paper.sqlite3")
W = os.environ.get("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
btc = json.load(open(os.path.join(W, "edge", "60m", "KRW-BTC.json")))
bt = [r[0] for r in btc]


def bpx(t):
    i = bisect.bisect_right(bt, t) - 1
    return btc[i][4]


def ts(s):
    return dt.datetime.fromisoformat(s).timestamp()


cx = sqlite3.connect("file:%s?mode=ro&immutable=1" % DB, uri=True); cx.row_factory = sqlite3.Row
pos = [dict(r) for r in cx.execute("select * from positions")]
ex = collections.defaultdict(list)
for r in cx.execute("select * from executions order by at,id"):
    ex[r["position_id"]].append(dict(r))
print("BTC (KRW) hourly closes, KST:")
t0 = int(dt.datetime(2026, 12, 4, 0, 0, tzinfo=KST).timestamp())
line = []
for k in range(0, 40, 3):
    t = t0 + k * 3600
    if t > bt[-1]:
        break
    line.append("%s %s" % (dt.datetime.fromtimestamp(t, KST).strftime("%d %Hh"), format(int(bpx(t)), ",")))
print("   " + " | ".join(line))
day = lambda d: (bpx(int(dt.datetime(2026, 12, d, 9, 0, tzinfo=KST).timestamp()) - 3600) / bpx(int(dt.datetime(2026, 12, d - 1, 9, 0, tzinfo=KST).timestamp()) - 3600) - 1) * 100
print("   BTC 09:00-to-09:00 KST: 12-04 %+.1f %%, 12-05 (to 14:00) %+.1f %%" % (day(4) if True else 0, 100 * (bpx(bt[-1]) / bpx(int(dt.datetime(2026, 12, 5, 9, 0, tzinfo=KST).timestamp()) - 3600) - 1)))
closed = [p for p in pos if p["status"] == "CLOSED"]
print()
print("closed positions %d of %d; first entry %s, last %s" % (len(closed), len(pos), min(p["entry_at"] for p in pos), max(p["entry_at"] for p in pos)))
print("| rule | tf | n | wins | mean % | KRW | exits (target / stop / other) |")
print("|---|---|---|---|---|---|---|")
by = collections.defaultdict(list)
for p in closed:
    by[p["rule"]].append(p)
for rule in ("LONG", "LONG_FULL", "SHORT_SAME", "SHORT_FULL", "SHORT_MIRROR", "SHORT_FULL_MIRROR"):
    g = by.get(rule, [])
    if not g:
        continue
    reasons = collections.Counter()
    for p in g:
        r = ex[p["id"]][-1]["reason"] if ex[p["id"]] else ""
        reasons["target" if "목표" in r or "TARGET" in r.upper() else "stop" if "손절" in r or "STOP" in r.upper() else "other"] += 1
    print("| %s | all | %d | %d | %+.2f | %+d | %d / %d / %d |" % (rule, len(g), sum(1 for p in g if p["net_pct"] > 0), statistics.mean(p["net_pct"] for p in g), sum(p["net_krw"] for p in g), reasons["target"], reasons["stop"], reasons["other"]))
print()
print("SHORT legs by entry period (KST):")
periods = (("12-04 23:35 - 12-05 03:00", "2026-12-04T23:35", "2026-12-05T03:00"), ("12-05 03:00 - 08:00", "2026-12-05T03:00", "2026-12-05T08:00"), ("12-05 08:00 - 12:00", "2026-12-05T08:00", "2026-12-05T12:00"), ("12-05 12:00 - 15:00", "2026-12-05T12:00", "2026-12-05T15:00"))
for lab, a, b in periods:
    for rule in ("SHORT_SAME", "SHORT_FULL", "SHORT_MIRROR"):
        g = [p for p in by.get(rule, []) if a <= p["entry_at"][:16] < b]
        if g:
            print("   %-26s %-12s n %2d wins %2d mean %+.2f %% KRW %+d" % (lab, rule, len(g), sum(1 for p in g if p["net_pct"] > 0), statistics.mean(p["net_pct"] for p in g), sum(p["net_krw"] for p in g)))
print()
print("SHORT_SAME + SHORT_FULL: the 12 worst trades")
bad = sorted([p for p in closed if p["rule"] in ("SHORT_SAME", "SHORT_FULL")], key=lambda p: p["net_pct"])[:12]
for p in bad:
    e = ex[p["id"]]
    t_in = ts(p["entry_at"]); t_out = ts(p["closed_at"])
    print("   %s %-5s %-11s %-11s entry %s closed %s result %+.1f %% stop %s target %s | BTC during the hold %+.2f %% | reason: %s" % (p["tf"], p["rule"], p["name"], p["leg"], p["entry_at"][5:16], p["closed_at"][5:16], p["net_pct"], p["stop"], p["target"], 100 * (bpx(t_out) / bpx(t_in) - 1), e[-1]["reason"] if e else ""))
print()
sym = collections.defaultdict(float)
for p in closed:
    if p["rule"] in ("SHORT_SAME", "SHORT_FULL"):
        sym[p["name"]] += p["net_krw"]
print("SHORT_SAME + SHORT_FULL KRW by coin (worst 6 / best 4): " + ", ".join("%s %+d" % kv for kv in sorted(sym.items(), key=lambda kv: kv[1])[:6]) + " ... " + ", ".join("%s %+d" % kv for kv in sorted(sym.items(), key=lambda kv: -kv[1])[:4]))
