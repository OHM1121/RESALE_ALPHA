"""2026-12-05 (owner: reference-bar entry only when the price at the reference bar's OCCURRENCE is in the lowest 20 % of the previous 4 hours (long on Upbit), the highest 20 % -> Bybit short test, win rate irrelevant;
Bybit 5 months of data if possible). The Bybit API cannot be read from this environment (HTTP 403), so this PART 2 runs the UNCHANGED reference-bar function d_upbit.ref_features on public Upbit KRW candles of the
80 most traded coins (frames 60m 150 days, 30m 150 days, 5m 30 days; coin volume included) as the price proxy of the same coins on Bybit, and measures what the entry gives:
  occurrence = bar whose ref_features record has ref_at = that bar (a fresh reference bar); location = (close - low) / (high - low) of the 4 hours BEFORE the bar (also with the bar's low);
  entry = the strategy's resting limit at the reference low (record['limit']), valid LIFE bars, filled when a later bar's low touches it (TOUCH) or trades 0.10 % through it (THROUGH), at min(limit, open);
  result after HOURS hours from the fill bar's close onward (no look-ahead into the fill bar): long = close / entry - 1, short = entry / close - 1 ... as - (close/entry - 1);
  costs: Upbit long = 0.10 % fee + the coin's own spread; Bybit short = 0.055 % x 2 taker + 0.04 % spread (funding not included, 8 h rate is ~0.01 %).
Output: per location group the mean net result (%, per trade), n, the two chronological halves, and the bootstrap 90 % interval over days. Env: ARTITRADE_ANALYSIS_WORK. Args: frame [LIFE]."""
import os, sys, json, glob, random, statistics, datetime as dt, collections
sys.path[:0] = ["/tmp/artitrade-native"]
from decimal import Decimal
import d_upbit
import bybit_public_v108 as B

WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
random.seed(5)
STEP = {"5m": 300, "30m": 1800, "60m": 3600}
HOURS = (4, 12, 24)
UPBIT_FEE = 0.10
SHORT_COST = 0.055 * 2 + 0.04


def load_series(frame):
    folder = os.path.join(WORK, "edge", frame.replace("m", "") + "mv")
    try:
        spread = json.load(open(os.path.join(WORK, "edge", "spread.json")))
    except OSError:
        spread = {}
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, "KRW-*.json"))):
        rows = json.load(open(f))
        if len(rows) >= 600:
            out[os.path.basename(f)[:-5]] = (rows, spread.get(os.path.basename(f)[:-5], 0.30))
    return out


def events(market, rows, frame):
    bars = [{"start": dt.datetime.fromtimestamp(r[0], dt.timezone.utc), "open": Decimal(str(r[1])), "high": Decimal(str(r[2])), "low": Decimal(str(r[3])), "close": Decimal(str(r[4])), "volume": Decimal(str(r[6]))} for r in rows]
    tick = B.infer_tick(bars[:300])
    per4h = 4 * 3600 // STEP[frame]
    out = []
    seen = set()
    for i in range(per4h + 20, len(bars) - 1):
        at = bars[i]["start"] + dt.timedelta(seconds=STEP[frame])
        try:
            rec = d_upbit.ref_features(bars[: i + 1], frame, market, tick, at)
        except Exception:
            continue
        if not rec or rec["ref_at"] in seen:
            continue
        ref_at = rec["ref_at"] if isinstance(rec["ref_at"], dt.datetime) else dt.datetime.fromisoformat(str(rec["ref_at"]))
        if ref_at != bars[i]["start"]:
            continue                                           # an older reference still valid: not a fresh occurrence
        seen.add(rec["ref_at"])
        win = rows[i - per4h:i]
        hi, lo = max(r[2] for r in win), min(r[3] for r in win)
        if hi <= lo:
            continue
        c, l = rows[i][4], rows[i][3]
        out.append({"i": i, "t": rows[i][0], "limit": float(rec["limit"]), "loc_close": (c - lo) / (hi - lo), "loc_low": (l - lo) / (hi - lo)})
    return out


def results(rows, ev, frame, life, rule):
    per_h = 3600 // STEP[frame]
    i0 = ev["i"]
    limit = ev["limit"]
    thr = limit * (1 - 0.0010) if rule == "THROUGH" else limit
    for k in range(i0 + 1, min(i0 + 1 + life, len(rows) - 1)):
        if rows[k][3] <= thr:
            entry = min(limit, rows[k][1])
            res = {}
            for h in HOURS:
                j = k + h * per_h
                if j >= len(rows):
                    return None
                res[h] = rows[j][4] / entry - 1
            return res
    return None


def boot(vals_by_day):
    days = list(vals_by_day)
    ms = []
    for _ in range(600):
        pick = [random.choice(days) for _ in days]
        v = [x for d in pick for x in vals_by_day[d]]
        ms.append(sum(v) / len(v))
    ms.sort()
    return ms[30], ms[569]


def main(frame, life, rule):
    series = load_series(frame)
    allev = []
    for market, (rows, spread) in series.items():
        for ev in events(market, rows, frame):
            r = results(rows, ev, frame, life, rule)
            if r:
                allev.append((ev, market, spread, r))
    allev.sort(key=lambda x: x[0]["t"])
    print("== %s  coins %d  fresh reference bars filled (%s fill, life %d bars): %d  (%s .. %s)" % (frame, len(series), rule, life, len(allev),
          dt.datetime.fromtimestamp(allev[0][0]["t"], dt.timezone.utc).date() if allev else "-", dt.datetime.fromtimestamp(allev[-1][0]["t"], dt.timezone.utc).date() if allev else "-"))
    if not allev:
        return
    qs = sorted(a[0]["loc_close"] for a in allev)
    print("   location of the bar's close: 10 %% %.2f  25 %% %.2f  median %.2f  75 %% %.2f  90 %% %.2f" % tuple(qs[int(q * len(qs))] for q in (0.1, 0.25, 0.5, 0.75, 0.9)))
    mid = len(allev) // 2
    groups = (("lowest 20 % (<= 0.2)", lambda x: x <= 0.2), ("20-80 %", lambda x: 0.2 < x < 0.8), ("highest 20 % (>= 0.8)", lambda x: x >= 0.8), ("  of which above the 4 h high (> 1.0)", lambda x: x > 1.0), ("all", lambda x: True))
    for basis in ("loc_close", "loc_low"):
        print("   location basis:", basis)
        for gname, fn in groups:
            sel = [(i, a) for i, a in enumerate(allev) if fn(a[0][basis])]
            if len(sel) < 8:
                print("     %-38s n %d (too few)" % (gname, len(sel))); continue
            line = "     %-38s n %4d" % (gname, len(sel))
            for h in HOURS:
                lg = [100 * a[3][h] - UPBIT_FEE - a[2] for _, a in sel]
                sh = [-100 * a[3][h] - SHORT_COST for _, a in sel]
                days = collections.defaultdict(list)
                for (_, a), v in zip(sel, lg):
                    days[a[0]["t"] // 86400].append(v)
                lo_, hi_ = boot(days)
                f1 = [v for (i, a), v in zip(sel, lg) if i < mid]; f2 = [v for (i, a), v in zip(sel, lg) if i >= mid]
                line += " | %dh long %+.2f%% (halves %+.2f/%+.2f, 90%% [%+.2f,%+.2f]) short %+.2f%%" % (h, statistics.mean(lg), statistics.mean(f1) if f1 else float("nan"), statistics.mean(f2) if f2 else float("nan"), lo_, hi_, statistics.mean(sh))
            print(line)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12, sys.argv[3] if len(sys.argv) > 3 else "TOUCH")
