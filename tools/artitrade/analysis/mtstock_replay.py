"""Stock MarketTrend: how many entry signals does the 11.20 rule produce on the KRX bars of an export, and how many became buys (owner item 2, 2026-12-03).

Rule replayed with the app's own functions: RSI(20) <= 30 on a COMPLETED bar starts a watch (length `rsi_track_hours(frame)`); the FIRST completed bar after the watch start that
closes above its Bollinger(20, 1.5) middle with the middle slope inside (-15, +20) degrees is the signal; the signal bar's end is the decision time. Frames 30m / 60m / day (5m retired).
Needs the export (ARTITRADE_LEDGER_ROOT) and the app source on PYTHONPATH (ARTITRADE_ANDROID/app/src/main/python)."""
import os, sys, sqlite3, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
ROOT = os.environ.get('ARTITRADE_LEDGER_ROOT', '/tmp/artitrade_ledger/').rstrip('/') + '/'
import new_legacy_1118_policy as nl
import market_trend_v043 as mt

KST = dt.timezone(dt.timedelta(hours=9))
STEP = {'30m': dt.timedelta(minutes=30), '60m': dt.timedelta(minutes=60), 'day': dt.timedelta(days=1)}


def bars(con, frame):
    out = collections.defaultdict(list)
    for code, ts, close in con.execute("SELECT code,ts,close FROM bars WHERE frame=? ORDER BY code,ts", (frame,)):
        out[code].append((dt.datetime.strptime(ts, '%Y%m%d%H%M%S').replace(tzinfo=KST), float(close)))
    return out


def replay(series, frame, since):
    signals = []
    step = STEP[frame]
    hours = nl.rsi_track_hours(frame)
    for code, rows in series.items():
        closes = []
        watch = None
        for start, close in rows:
            end = start + step
            closes.append(close)
            if len(closes) < 22:
                continue
            rsi = mt.rsi20(closes)
            if rsi is None:
                continue
            if watch is not None and end > watch + dt.timedelta(hours=hours):
                watch = None
            if watch is not None and end > watch:
                cond = nl.closed_bar_entry_condition(closes[-21:], end, watch)
                if cond is not None:
                    if end >= since:
                        signals.append((code, frame, end, close, rsi))
                    watch = None                              # one cycle ends with its first qualifying bar
                    continue
                if rsi > 30:
                    pass
            if rsi <= 30 and watch is None:
                watch = end
    return signals


if __name__ == '__main__':
    con = sqlite3.connect('file:%sstock/ARTITRADE_D.sqlite3?mode=ro&immutable=1' % ROOT, uri=True)
    since = dt.datetime(2026, 11, 20, tzinfo=KST)
    total = []
    for frame in ('30m', '60m', 'day'):
        sig = replay(bars(con, frame), frame, since)
        total += sig
        print(frame, 'signals since', since.date(), len(sig), 'stocks', len({s[0] for s in sig}))
    by_day = collections.Counter(s[2].strftime('%m-%d') for s in total)
    print('per day', dict(sorted(by_day.items())))
    for s in sorted(total, key=lambda s: s[2])[:60]:
        print(s[0], s[1], s[2].strftime('%m-%d %H:%M'), 'close', s[3], 'rsi %.1f' % s[4])
