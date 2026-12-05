"""2026-12-05 (owner: "강제 전량 매도 청산 기준을 ATR3 규칙으로 바꾸면 원장 기준 성과가 어떻게 바뀌나, 숏 제외"):
replay of every CLOSED coin position of the ledger with the forced full-sale stop replaced by  stop = entry - K x ATR(N) with the OWNER'S definition K = 2, N = 3: stop width % = ATR(3) at the buy / price x 100 x 2 (strategy frame, the last 3 completed bars before the buy).
* kept as they happened: every non-stop sale (TP1 / TP2 / trailing / return-to-entry / time / market-score exit), at its time, price and quantity;
* removed: stop-type sales (reasons with STOP: hard stop, reference hard stop, lookback-low close stop, -15 %);
* added: when a bar's low reaches the ATR stop, the quantity still held is sold at the stop (or at the bar's open if it gapped below);
* after a removed stop the rest is held until the ATR stop, the first target (whole rest sold there, an approximation) or the strategy's holding time.
Bars: public Upbit candles of the strategy frame (fetched once into <WORK>/atr3/). Fee 0.05 % a side. Env: ARTITRADE_LEDGER_ROOT, ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, time, bisect, statistics, urllib.request, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import load

WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
FEE = 0.0005
K = float(os.environ.get("ATR_K", "2"))            # owner definition 2026-12-05: stop width % = ATR(3) at the buy / price x 100 x 2  ->  stop = entry - 2 x ATR(3)
N = int(os.environ.get("ATR_N", "3"))              # ATR period (simple mean of the true range of the last N completed bars of the strategy frame)
UNIT = {"5m": 5, "30m": 30, "60m": 60}
STEP = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}
HOLD_H = {"5m": 48, "30m": 80, "60m": 120, "day": 360}


def get(u):
    for i in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=20).read())
        except Exception:
            time.sleep(1 + i)
    return []


def bars(symbol, tf, start, end):
    folder = os.path.join(WORK, "atr3"); os.makedirs(folder, exist_ok=True)
    f = os.path.join(folder, "%s_%s_%d.json" % (symbol, tf, int(start)))
    if os.path.exists(f):
        return json.load(open(f))
    path = "days" if tf == "day" else "minutes/%d" % UNIT[tf]
    out, to = {}, dt.datetime.fromtimestamp(end, dt.timezone.utc)
    while True:
        d = get("https://api.upbit.com/v1/candles/%s?market=%s&count=200&to=%s" % (path, symbol, to.strftime("%Y-%m-%dT%H:%M:%SZ")))
        time.sleep(0.12)
        if not d:
            break
        for c in d:
            t = int(dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00").timestamp())
            out[t] = [t, c["opening_price"], c["high_price"], c["low_price"], c["trade_price"]]
        oldest = min(int(dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00").timestamp()) for c in d)
        if oldest <= start or len(d) < 200:
            break
        to = dt.datetime.fromtimestamp(oldest, dt.timezone.utc)
    rows = [out[k] for k in sorted(out)]
    json.dump(rows, open(f, "w"))
    return rows


def is_stop(reason):
    r = str(reason or "").upper()
    return "STOP" in r and "TRAIL" not in r and "PLUS_1" not in r and "FLOOR" not in r


def replay(p, tf_bars, tf, target_pct):
    step = STEP[tf]
    ts = [b[0] for b in tf_bars]
    i0 = bisect.bisect_right(ts, p["entry_t"] - step) - 1                 # last bar COMPLETED before the buy
    if i0 < N + 2:
        return None
    tr = [max(tf_bars[k][2] - tf_bars[k][3], abs(tf_bars[k][2] - tf_bars[k - 1][4]), abs(tf_bars[k][3] - tf_bars[k - 1][4])) for k in range(i0 - N + 1, i0 + 1)]
    atr = sum(tr) / N
    e = p["entry"]
    stop = e - K * atr
    qty = p["qty0"]
    proceeds = 0.0
    keep = [(t, px, q) for (t, px, q), why in zip(p["sells"], p["reasons"]) if not is_stop(why)]
    removed = any(is_stop(w) for w in p["reasons"])
    end_t = max(p["exit_t"], p["entry_t"] + HOLD_H[tf] * 3600) if removed else p["exit_t"]
    tgt = e * (1 + target_pct / 100)
    k = bisect.bisect_right(ts, p["entry_t"]) - 1                          # the bar the buy happened in
    keep.sort()
    ki = 0
    out_reason = "ACTUAL"
    for j in range(max(k, 0), len(tf_bars)):
        b = tf_bars[j]
        bar_end = b[0] + step
        while ki < len(keep) and keep[ki][0] < bar_end:                    # real non-stop sales of this bar
            t, px, q = keep[ki]; ki += 1
            q = min(q, qty)
            proceeds += px * q * (1 - FEE); qty -= q
        if qty <= 1e-9 * p["qty0"]:
            qty = 0; break
        entry_bar = b[0] <= p["entry_t"]
        if (not entry_bar and b[3] <= stop) or (entry_bar and b[4] <= stop):   # the buy bar's low may lie before the buy: only its close counts
            px = stop if entry_bar else min(stop, b[1])
            proceeds += px * qty * (1 - FEE); qty = 0; out_reason = "ATR3_STOP"; break
        if removed and ki >= len(keep) and bar_end > p["exit_t"] and b[2] >= tgt:
            proceeds += tgt * qty * (1 - FEE); qty = 0; out_reason = "TARGET_AFTER_REMOVED_STOP"; break
        if bar_end >= end_t and ki >= len(keep):
            proceeds += b[4] * qty * (1 - FEE); qty = 0; out_reason = "HOLD_END"; break
    if qty > 1e-12:
        return None
    invested = e * p["qty0"] * (1 + FEE)
    return 100 * (proceeds / invested - 1), out_reason, 100 * K * atr / e


def main():
    P = [p for p in load.all_coin() if not (p["src"] == "coin_ma" and len(p["sells"]) > 20)]
    target = {"coin_ma": {"5m": 2.0, "30m": 3.0, "60m": 3.5, "day": 4.0}, "coin_ref": {"5m": 2.0, "30m": 3.0, "60m": 3.5, "day": 4.0}, "coin_trend": {"30m": 3.0, "60m": 3.5, "day": 4.0}}
    rows = []
    for p in P:
        tf = p["tf"]
        if tf not in STEP:
            continue
        start = p["entry_t"] - 20 * STEP[tf]
        end = max(p["exit_t"], p["entry_t"] + HOLD_H[tf] * 3600) + STEP[tf]
        b = bars(p["symbol"], tf, start, min(end, time.time()))
        r = replay(p, b, tf, target[p["src"]].get(tf, 3.0))
        if r:
            rows.append((p, r))
    name = {"coin_ma": "코인 MA", "coin_ref": "코인 기준봉", "coin_trend": "코인 마켓트렌드"}
    groups = collections.defaultdict(list)
    for p, r in rows:
        groups[(name[p["src"]], p["tf"])].append((p, r))
        groups[(name[p["src"]], "전체")].append((p, r))
        groups[("전 코인", "전체")].append((p, r))
    print("ATR(%d) x %.1f; positions replayed %d" % (N, K, len(rows)))
    print("strategy | frame | n | actual: win / mean / KRW | ATR%d stop: win / mean / KRW-equivalent | stop width median | ATR stops hit | halves (mean diff)" % K)
    for key in sorted(groups, key=lambda k: (k[0] != "전 코인", k)):
        g = sorted(groups[key], key=lambda x: x[0]["entry_t"])
        a = [p["ret"] for p, _ in g]; b = [r[0] for _, r in g]
        inv = [p["invested"] for p, _ in g]
        h = len(g) // 2
        d1 = statistics.mean(y - x for x, y in zip(a[:h], b[:h])) if h else float("nan")
        d2 = statistics.mean(y - x for x, y in zip(a[h:], b[h:]))
        print("%s | %s | %d | %.0f%% / %+.2f%% / %+.0f | %.0f%% / %+.2f%% / %+.0f | %.1f%% | %d | %+.2f / %+.2f" % (
            key[0], key[1], len(g), 100 * sum(1 for x in a if x > 0) / len(a), statistics.mean(a), sum(x * i / 100 for x, i in zip(a, inv)),
            100 * sum(1 for x in b if x > 0) / len(b), statistics.mean(b), sum(x * i / 100 for x, i in zip(b, inv)),
            statistics.median(r[2] for _, r in g), sum(1 for _, r in g if r[1] == "ATR3_STOP"), d1, d2))


if __name__ == "__main__":
    main()
