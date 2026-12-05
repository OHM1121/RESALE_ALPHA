"""capsearch.py follow-up: the one theme that repeats among the rules that held on the unseen half = 'market-wide sell-off (breadth: >= 11 of the 20 liquid coins down >= 5 % in 24 h) AND this coin fell >= 2.9 % in the last 4 h',
stop 8 % / target +8 % / hold 48 h. Here: how many DAYS, how the result looks if we take only the first 1 (or 2) signals per day (the owner's 1-2 trades a day), per month, how much comes from the best 3 days, and variants of stop / target. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, datetime as dt, statistics, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capsearch as S

ev = S.build()
K = dt.timezone(dt.timedelta(hours=9))
def sel(e, br=11, r4=-2.9):
    f = e[2]
    return f["breadth: coins down >= 5%"] >= br and f["ret4h (%)"] <= r4
for br, r4 in ((11, -2.9), (11, -2.0), (9, -2.9), (13, -2.9)):
    s = [e for e in ev if sel(e, br, r4)]
    byday = collections.defaultdict(list)
    for e in s:
        byday[dt.datetime.fromtimestamp(e[0], K).strftime("%Y-%m-%d")].append(e)
    print("=== breadth >= %d AND 4h return <= %.1f %%: %d events on %d days" % (br, r4, len(s), len(byday)))
    for cfg in ((8, 8, 48), (10, 8, 48), (8, 5, 48), (8, None, 48), (10, 5, 48), (8, 8, 24)):
        row = []
        for label, k in (("all events", None), ("first 2 per day", 2), ("first 1 per day", 1)):
            vals = []; days = []
            for d, es in sorted(byday.items()):
                es = sorted(es, key=lambda e: e[0])
                pick = es if k is None else es[:k]
                dv = [e[3][cfg] for e in pick]
                vals += dv; days.append(sum(dv) / len(dv))
            row.append("%s n %3d win %2.0f%% mean %+.2f%% (day-avg %+.2f%%)" % (label, len(vals), 100 * sum(1 for v in vals if v > 0) / len(vals), statistics.mean(vals), statistics.mean(days)))
        print("   stop %2d%% target %-5s hold %dh | %s" % (cfg[0], ("+%d%%" % cfg[1]) if cfg[1] else "none", cfg[2], " | ".join(row)))
    # detail for the main config, first per day
    cfg = (8, 8, 48)
    first = []
    for d, es in sorted(byday.items()):
        e = sorted(es, key=lambda e: e[0])[0]
        first.append((d, e[1], e[3][cfg], e[2]["breadth: coins down >= 5%"]))
    if (br, r4) == (11, -2.9):
        print("   first signal per day, stop 8 / target +8 / hold 48h:")
        for d, m, r, b in first:
            print("      %s %-11s %+6.2f%%  (breadth %d)" % (d, m, r, b))
        tot = sum(r for _, _, r, _ in first)
        top3 = sum(sorted((r for _, _, r, _ in first), reverse=True)[:3])
        mo = collections.defaultdict(list)
        for d, m, r, b in first:
            mo[d[:7]].append(r)
        print("   by month: %s" % ", ".join("%s n %d win %.0f%% mean %+.2f%%" % (k, len(v), 100 * sum(1 for x in v if x > 0) / len(v), statistics.mean(v)) for k, v in sorted(mo.items())))
        print("   total %+.1f%% over %d days; best 3 days give %+.1f%% (rest %+.1f%%)" % (tot, len(first), top3, tot - top3))
