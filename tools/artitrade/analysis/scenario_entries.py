"""2026-12-11 scenario study step 1: replay the coin MA (REVERSAL_UP) and coin MarketTrend entry rules of the APP (the app's own policy functions) over 3 years of
Upbit 5-minute candles and write every entry point. Usage: scenario_entries.py <candle dir with 5m/<MARKET>.csv> <out json> [MARKET ...]
Entry price = the close of the signal bar (the app buys at the ask of the last seconds; fee / slippage are added later by the study). Frames 30m / 60m / day (5m is stopped in the app).
Not replayed (UNVERIFIED, listed in the report): market-score gates, listing-age checks, ATR / regime blocks, slot limits, the 15-second limit-order fill, the entry-window 10..2 s price."""
import csv, datetime as dt, json, os, sys
from decimal import Decimal
APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ARTITRADE_ANDROID", "app", "src", "main", "python")
sys.path.insert(0, APP)
import ma_v067_policy as ma
import new_legacy_1118_policy as nl
import market_trend_v043 as mt

FRAME_MIN = {"30m": 30, "60m": 60, "day": 1440}
UTC = dt.timezone.utc


def load(path):
    rows = [(int(float(r[0])), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in csv.reader(open(path))]
    rows.sort(); return rows


def bars(rows, minutes):
    """Completed bars from 5-minute candles: (end_epoch, o, h, l, c, v). Day bars close at 00:00 UTC (09:00 KST)."""
    step = minutes * 60; out = {}
    for t, o, h, l, c, v in rows:
        k = t // step
        b = out.get(k)
        if b is None: out[k] = [t, o, h, l, c, v, t]
        else:
            b[2] = max(b[2], h); b[3] = min(b[3], l); b[4] = c; b[5] += v; b[6] = t
    res = []
    for k in sorted(out):
        b = out[k]
        if b[6] - k * step < step - 300: continue            # incomplete (last 5-minute candle of the bar missing)
        res.append(((k + 1) * step, b[1], b[2], b[3], b[4], b[5]))
    return res


def replay_market(market, rows):
    entries = []
    for frame, minutes in FRAME_MIN.items():
        bb = bars(rows, minutes)
        closes = [Decimal(repr(b[4])) for b in bb]
        fl = [b[4] for b in bb]
        last_ma = -10**9; watch_until = None; open_until = {"MA": -1, "MT": -1}
        hold_ma = {"30m": 80 * 3600, "60m": 80 * 3600, "day": 80 * 3600}
        for i in range(121, len(bb)):
            end = bb[i][0]
            # --- coin MA: first forming short-4 up at the close of bar i (price = this bar's close, history = the bars before it)
            if end >= open_until["MA"]:
                verdict = ma.upward_transition_on_forming(closes[max(0, i - 400):i], closes[i], 5, ma120_down=ma.ma120_down_required("coin"))
                if verdict.get("kind") == "REVERSAL_UP":
                    entries.append({"market": market, "strategy": "MA", "frame": frame, "entry_epoch": end, "entry": bb[i][4], "bar": i})
                    open_until["MA"] = end + 1   # one entry per bar is enough for path study
            # --- coin MarketTrend: RSI20 <= 30 starts a watch; the first completed bar inside the watch whose close is above the Bollinger middle with slope in (-15, +20)
            rsi = mt.rsi20(fl[max(0, i - 200):i + 1])
            hours = nl.rsi_track_hours(frame)
            if rsi is not None and rsi <= 30:
                if watch_until is None or end > watch_until:
                    watch_start = end
                watch_until = end + hours * 3600
            if watch_until is not None and end <= watch_until and end >= (watch_start if rsi is None or rsi > 30 or True else 0) and i >= 21 and end >= open_until["MT"]:
                res = nl.closed_bar_entry_condition(fl[i - 20:i + 1])
                if res is not None and end > watch_start:
                    entries.append({"market": market, "strategy": "MT", "frame": frame, "entry_epoch": end, "entry": bb[i][4], "bar": i})
                    watch_until = None
                    open_until["MT"] = end + 1
    return entries


if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    names = sys.argv[3:] or sorted(f[:-4] for f in os.listdir(os.path.join(src, "5m")) if f.endswith(".csv"))
    allx = []
    for m in names:
        p = os.path.join(src, "5m", m + ".csv")
        if not os.path.exists(p): continue
        rows = load(p)
        e = replay_market(m, rows)
        allx += e
        print(m, len(rows), "candles", len(e), "entries", flush=True)
    json.dump(allx, open(out, "w"))
    print("total", len(allx))
