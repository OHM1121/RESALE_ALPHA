"""2026-12-05 (owner: "5 concrete examples from OUR fills: which coin, bought when, at what time did the spread widen"): for the coin buys that fall inside the recorded bid / ask windows
(AI_RESEARCH_V040.best_book_observations_v058: a quote every ~2 s) print a per-minute timeline around the buy: mean spread %, the spread as a multiple of that coin's median in the window, the mid price and its change
against the buy minute, then the minute the spread first widened (>= 2.5 x median) before / after the buy, the biggest mid move in the next 10 / 30 minutes, and what the ledger booked. Args: root of a restored export, then
 'strategy:market:ISO-entry-time' items."""
import sys, sqlite3, statistics, datetime as dt, collections
KST = dt.timezone(dt.timedelta(hours=9))


def main(root, items, before=12, after=20):
    cx = sqlite3.connect("file:%s/coin/ai/AI_RESEARCH_V040.sqlite3?mode=ro&immutable=1" % root, uri=True)
    for it in items:
        strat, market, at = it.split(":", 2)
        t_buy = dt.datetime.fromisoformat(at)
        ms = int(t_buy.timestamp() * 1000)
        allrows = cx.execute("select quote_ms,bid,ask from best_book_observations_v058 where symbol=? order by quote_ms", (market,)).fetchall()
        sp = [200 * (a - b) / (a + b) for _, b, a in allrows]
        med = statistics.median(sp)
        rows = [r for r in allrows if ms - before * 60000 <= r[0] <= ms + after * 60000]
        print("=" * 100)
        print("%s  %s  bought %s KST  (the coin's median spread in this recording: %.3f %%, quotes in window: %d)" % (strat, market, t_buy.astimezone(KST).strftime("%m-%d %H:%M:%S"), med, len(rows)))
        mins = collections.OrderedDict()
        for q, b, a in rows:
            k = (q - ms) // 60000
            mins.setdefault(k, []).append((q, b, a))
        buy_mid = None
        for k, v in mins.items():
            if k == 0:
                buy_mid = statistics.mean((b + a) / 2 for _, b, a in v)
        if buy_mid is None:
            near = [x for x in rows if abs(x[0] - ms) <= 90000]
            buy_mid = statistics.mean((b + a) / 2 for _, b, a in near) if near else None
        first_wide_before = first_wide_after = None
        print("   min vs buy | mean spread % | x median | mid price (change vs buy) | note")
        for k, v in mins.items():
            s = statistics.mean(200 * (a - b) / (a + b) for _, b, a in v)
            mid = statistics.mean((b + a) / 2 for _, b, a in v)
            rel = s / med
            note = ""
            if rel >= 2.5:
                note = "SPREAD WIDE"
                if k < 0 and first_wide_before is None:
                    first_wide_before = k
                if k >= 0 and first_wide_after is None:
                    first_wide_after = k
            if k == 0:
                note += "  <-- BUY"
            print("   %+4d       | %.3f        | %.1f x    | %-12s (%+.2f %%)       | %s" % (k, s, rel, ("%g" % mid), 100 * (mid / buy_mid - 1) if buy_mid else 0, note))
        if buy_mid:
            after_rows = [(q, (b + a) / 2) for q, b, a in rows if q >= ms]
            for horizon in (10, 30):
                w = [m for q, m in after_rows if q <= ms + horizon * 60000]
                if w:
                    print("   next %2d min: highest %+.2f %%, lowest %+.2f %% of the buy-minute mid" % (horizon, 100 * (max(w) / buy_mid - 1), 100 * (min(w) / buy_mid - 1)))
        print("   spread first wide (>= 2.5 x median): before the buy %s; at / after the buy %s" % (("%d min" % first_wide_before) if first_wide_before is not None else "no", ("+%d min" % first_wide_after) if first_wide_after is not None else "no"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
