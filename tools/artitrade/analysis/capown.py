"""2026-12-05 (owner: apply what the research found to MY existing strategies, each one fitted, not a copy of the research rules).
The owner's three coin strategies, 60-minute frame, on ~2 years of Upbit hourly candles (60 coins, with coin volume), entry rules and exit ladders rebuilt from the app's own code:
  REF  reference bar: the UNCHANGED vendor d_upbit.ref_features (fresh reference bar), resting buy limit at the bar's low valid LIFE = 3 bars, first target +3.5 % (30 % sold), stop = entry - (bar high - bar low), after the first sale stop at entry +1 %, second target +2.5 % above the first (50 % of the rest), trail 3 % after it, hard stop -15 %, expiry 120 h.
  MA   REVERSAL_UP (5/10/20/60 lines rising, all below MA120, first formed; edgetest.ma_shape), bought at the next open; ladder as ma_v067_policy (30 % at +3.5 %, entry +1 % stop after it, 50 % of the rest at +2.5 % above, trail 3 %, -15 % stop, a closed bar below the lowest low of the last 50 bars = sell all, expiry 120 h).
  MT   MarketTrend (RSI20 <= 30 touch, first close above the Bollinger middle; edgetest.mt_shape), bought at the next open; first target = the entry bar's high (width capped 3 %), second = first x (1 + width), 30 / 35 / 35 %, entry re-touch exit, trail 5 %, stop -15 %, closed bar below the lowest low of the last 20 bars, expiry 120 h.
RESEARCH BLOCKS added one at a time or together (all known at the decision): BTC regime gate (none / BTC > 50-day / BTC > 200-day / BTC 20-day return > 0), BTC reaction exit (sell the rest when BTC falls D % from its high since the entry, D 0.8 / 1.2), market sell-off gate (>= 6 of the 60 coins down >= 5 % in 24 h; 'only on such days' / 'not on such days'),
patient entry (MA / MT only: resting buy limit 1 % / 2 % below the signal close within 4 bars instead of the immediate buy). Net of fee + the coin's spread. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir; PYTHONPATH must contain /tmp/artitrade-native and the app python dir."""
import os, sys, json, glob, statistics, collections, itertools, pickle, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import edgetest as E
W = E.WORK
LIFE = 3
T1 = 3.5; T2X = 2.5; TRAIL = 3.0


def load_coins():
    out = {}
    for f in sorted(glob.glob(os.path.join(W, "edge", "60m", "KRW-*.json"))):
        rows = json.load(open(f))
        if len(rows) >= 800:
            out[os.path.basename(f)[:-5]] = rows
    return out


def ref_events(market, rows):
    import refbt
    try:
        return refbt.events(market, rows, "60m")
    except Exception:
        return []


def events_for(coins):
    ev = {"REF": [], "MA": [], "MT": []}
    xs = {}
    for m, rows in coins.items():
        x = E.indicators(rows); xs[m] = x
        for i in range(130, len(rows) - 130):
            if E.ma_shape(x, i) and not E.ma_shape(x, i - 1):
                ev["MA"].append({"m": m, "i": i})
            if E.mt_shape(x, i, 24):
                ev["MT"].append({"m": m, "i": i})
        for e in ref_events(m, rows):
            if e["i"] < len(rows) - 130:
                ev["REF"].append({"m": m, "i": e["i"], "limit": e["limit"]})
    return ev, xs


def sim(kind, rows, x, ev, entry_i, entry, btc, btc_t, D, cost):
    """returns (net %, exit_index, first_target_hit). hourly path, stops before targets inside a bar."""
    n = len(rows)
    sig = ev["i"]
    h_sig, l_sig = rows[sig][2], rows[sig][3]
    if kind == "REF":
        rng = h_sig - l_sig
        stop0 = max(entry - rng, entry * 0.85); t1 = entry * (1 + T1 / 100); t2 = t1 * (1 + T2X / 100); trail = TRAIL / 100; f1 = 0.30; f2 = 0.50; lb = None; hold = 120
    elif kind == "MA":
        stop0 = entry * 0.85; t1 = entry * (1 + T1 / 100); t2 = t1 * (1 + T2X / 100); trail = TRAIL / 100; f1 = 0.30; f2 = 0.50; lb = min(r[3] for r in rows[sig - 49:sig + 1]); hold = 120
    else:
        d = min(0.03, (h_sig - l_sig) / h_sig) if h_sig > 0 else 0.02
        t1 = entry * (1 + d) if entry >= h_sig else h_sig
        t2 = t1 * (1 + d); stop0 = entry * 0.85; trail = 0.05; f1 = 0.30; f2 = 0.35 / 0.70; lb = min(r[3] for r in rows[sig - 19:sig + 1]); hold = 120
    qty = 1.0; pnl = 0.0; stage = 0; peak = entry; seen_above = False; first_hit = False
    bhi = None
    bi = np.searchsorted(btc_t, rows[entry_i][0])
    for k in range(entry_i, min(n, entry_i + hold + 1)):
        o, h, l, c = rows[k][1], rows[k][2], rows[k][3], rows[k][4]
        if k == entry_i and kind != "REF":
            pass
        # BTC reaction exit uses the BTC close of the PREVIOUS hour (known at this bar's open)
        if D and k > entry_i:
            j = np.searchsorted(btc_t, rows[k - 1][0])
            if j < len(btc):
                seg = btc[max(bi, 0):j + 1]
                if len(seg) and btc[j] <= seg.max() * (1 - D / 100):
                    pnl += qty * (o / entry - 1); qty = 0; return 100 * pnl - cost, k, first_hit
        stopL = stop0
        if stage >= 1:
            stopL = max(stopL, entry * 1.01) if kind != "MT" else stopL
        if l <= stopL and not (kind == "MT" and stage >= 1):
            px = min(stopL, o); pnl += qty * (px / entry - 1); return 100 * pnl - cost, k, first_hit
        if kind == "MT":
            if h > entry:
                seen_above = True
            if stage == 0 and seen_above and l <= entry and k > entry_i:
                pnl += qty * (entry / entry - 1); return 100 * pnl - cost, k, first_hit
            if stage == 1 and l <= t1:
                pnl += qty * (min(t1, o) / entry - 1); return 100 * pnl - cost, k, first_hit
        if stage == 0 and h >= t1:
            pnl += f1 * (max(t1, o) / entry - 1) if False else f1 * (t1 / entry - 1); qty -= f1; stage = 1; first_hit = True; peak = max(peak, h)
            if kind == "MT" and False:
                pass
            if h >= t2 and False:
                pass
        elif stage == 1 and h >= t2:
            q2 = qty * f2 if kind != "MT" else min(qty, 0.35)
            pnl += q2 * (t2 / entry - 1); qty -= q2; stage = 2; peak = max(peak, h)
        elif stage >= 2:
            peak = max(peak, h)
            tr = peak * (1 - trail) if kind != "MT" else max(t2, peak * 0.96)
            floor = t1 if kind != "MT" else t2
            if l <= max(tr, floor if kind != "MT" else 0):
                px = min(max(tr, floor if kind != "MT" else tr), o) if kind != "MT" else min(tr, o)
                pnl += qty * (px / entry - 1); return 100 * pnl - cost, k, first_hit
        if lb is not None and c < lb:
            pnl += qty * (c / entry - 1); return 100 * pnl - cost, k, first_hit
    k = min(n - 1, entry_i + hold)
    pnl += qty * (rows[k][4] / entry - 1)
    return 100 * pnl - cost, k, first_hit


def main():
    coins = load_coins()
    print("coins %d" % len(coins))
    cache = os.path.join(W, "capown_events.pkl")
    if os.path.exists(cache):
        ev, xs = pickle.load(open(cache, "rb"))
    else:
        ev, xs = events_for(coins)
        pickle.dump((ev, xs), open(cache, "wb"))
    print("events: REF %d, MA %d, MT %d" % (len(ev["REF"]), len(ev["MA"]), len(ev["MT"])))
    btc_rows = coins["KRW-BTC"]
    btc_t = np.array([r[0] for r in btc_rows]); btc = np.array([r[4] for r in btc_rows])
    # BTC regime per hour index (daily averages from the hourly close)
    ma50 = np.convolve(btc, np.ones(1200) / 1200, "full")[:len(btc)]; ma200 = np.convolve(btc, np.ones(4800) / 4800, "full")[:len(btc)]
    ma50[:1200] = np.nan; ma200[:4800] = np.nan
    r20 = np.full(len(btc), np.nan); r20[480:] = btc[480:] / btc[:-480] - 1
    # breadth: coins down >= 5 % in 24 h at each hour timestamp
    cnt = collections.Counter()
    for m, rows in coins.items():
        for i in range(24, len(rows)):
            if rows[i][4] / rows[i - 24][4] - 1 <= -0.05:
                cnt[rows[i][0]] += 1
    gate = {"none": lambda j: True, "BTC>50d": lambda j: bool(btc[j] > ma50[j]), "BTC>200d": lambda j: bool(btc[j] > ma200[j]), "BTC20d>0": lambda j: bool(r20[j] > 0)}
    res = {}
    for kind in ("REF", "MA", "MT"):
        for gname, dexit, brd, pat in itertools.product(gate, (0, 0.8, 1.2), ("any", "selloff", "calm"), ((0, 0) if kind == "REF" else (0, 1, 2))):
            trades = []; free = {}
            for e in sorted(ev[kind], key=lambda e: coins[e["m"]][e["i"]][0]):
                m = e["m"]; rows = coins[m]; i = e["i"]; x = xs[m]
                t = rows[i][0]
                if t < free.get(m, 0):
                    continue
                j = int(np.searchsorted(btc_t, t))
                if j >= len(btc) or not gate[gname](j):
                    continue
                b = cnt.get(t, 0)
                if (brd == "selloff" and b < 6) or (brd == "calm" and b >= 6):
                    continue
                cost = E.coin_cost(m, -1.0)
                if kind == "REF":
                    lim = e["limit"]; fi = None
                    for k in range(i + 1, min(i + 1 + LIFE, len(rows) - 125)):
                        if rows[k][3] <= lim:
                            fi = k; entry = min(lim, rows[k][1]); break
                    if fi is None:
                        continue
                elif pat == 0:
                    fi = i + 1; entry = rows[i + 1][1]
                else:
                    lim = rows[i][4] * (1 - pat / 100); fi = None
                    for k in range(i + 1, i + 5):
                        if rows[k][3] <= lim:
                            fi = k; entry = min(lim, rows[k][1]); break
                    if fi is None:
                        continue
                r, kx, hit = sim(kind, rows, x, e, fi, entry, btc, btc_t, dexit, cost)
                free[m] = rows[kx][0] + 3600
                trades.append(dict(t0=rows[fi][0], t1=rows[kx][0], r=r, hit=hit, m=m))
            res[(kind, gname, dexit, brd, pat)] = trades
    allt = sorted(x["t0"] for v in res.values() for x in v)
    cuts = (allt[len(allt) // 3], allt[2 * len(allt) // 3])
    pickle.dump(res, open(os.path.join(W, "capown_trades.pkl"), "wb"))
    def stats(tr):
        r = [x["r"] for x in tr]
        th = []
        for k in range(3):
            xs_ = [x["r"] for x in tr if (k == 0 and x["t0"] < cuts[0]) or (k == 1 and cuts[0] <= x["t0"] < cuts[1]) or (k == 2 and x["t0"] >= cuts[1])]
            th.append(statistics.mean(xs_) if len(xs_) >= 10 else float("nan"))
        return len(r), statistics.mean(r), 100 * sum(1 for x in tr if x["hit"]) / len(r), th
    for kind in ("REF", "MA", "MT"):
        base = res[(kind, "none", 0, "any", 0)]
        print()
        print("=== %s: as-is (rebuilt) n %d, mean %+.2f %%, first target reached %.0f %%, thirds %s" % ((kind,) + (stats(base)[0], stats(base)[1], stats(base)[2], " / ".join("%+.2f" % v for v in stats(base)[3]))))
        rows_ = []
        for key, tr in res.items():
            if key[0] != kind or len(tr) < 40:
                continue
            s = stats(tr)
            rows_.append((s, key))
        rob = [r for r in rows_ if r[0][0] >= 60 and all((not np.isnan(v)) and v > 0 for v in r[0][3])]
        print("   combinations with >= 40 trades %d; robust (n >= 60, three thirds positive) %d" % (len(rows_), len(rob)))
        for s, key in sorted(rob, key=lambda r: -min(r[0][3]))[:8]:
            print("   BTC gate %-8s BTC exit %-3s market %-7s patient %s %%: n %4d mean %+.2f%% first target %3.0f%% thirds %+.2f / %+.2f / %+.2f" % (key[1], key[2], key[3], key[4], s[0], s[1], s[2], *s[3]))
        for pos, nm in ((1, "BTC gate"), (2, "BTC exit D"), (3, "market breadth"), (4, "patient limit %")):
            agg = collections.defaultdict(list)
            for s, key in rows_:
                agg[key[pos]].append(s[1])
            print("   %-16s %s" % (nm, "  ".join("%s: %+.2f%% (%d)" % (k, statistics.mean(v), len(v)) for k, v in agg.items())))


if __name__ == "__main__":
    main()
