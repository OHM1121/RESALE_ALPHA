"""2026-12-06 (owner: 'some months BTC is above the 50-day line AND goes below it - does the table make sense?'). Finding: the long sleeve (candidate 4) used the Upbit KRW BTC 50-day line, the short sleeve (candidate 1) used the Binance BTCUSDT 50-day line; the two lines disagree on 90 of 746 days (41 days both sleeves allowed, 49 days neither), so 'swapping' was not one switch.
This script runs candidates 1 and 4 with ONE regime series for both: U = Upbit KRW BTC (long > 50-day, short < 50-day), B = Binance BTCUSDT (same). Rules otherwise unchanged (not re-searched). Prints the month table and the number of days both / neither sleeve is allowed. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, statistics, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capshort2 as S
import capnew2 as N
import capproof as P
import capproof1 as P1

C4 = (20, 150, 6, 4, "ma5")


def short_book(tr):
    tr = sorted(tr, key=lambda x: x["t0"]); open_ = []; perday = collections.Counter(); sh = []
    for x in tr:
        if perday[x["t0"] // 86400] >= 2:
            continue
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; sh.append(dict(x, pnl=50.0 * x["r"] / 100))
    return sh


def run(option):
    ad = M.daily_all(); perp = S.load_perp()
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    p = perp["BTC"][0].set_index("d")["c"]; pma = p.rolling(50).mean()
    krw_up = {int(d): bool(k[d] > kma[d]) for d in k.index if not np.isnan(kma[d])}
    bin_up = {int(d): bool(p[d] > pma[d]) for d in p.index if not np.isnan(pma[d])}
    reg = krw_up if option == "U" else bin_up
    W = P.World(ad)
    W.up = reg
    for m, pc in W.coins.items():
        pc["up"] = np.array([reg.get(int(d), False) for d in pc["dd"]])
    long_tk = N.book(W.run(C4))
    Pp = P1.prepare(perp)
    for coin, pc in Pp.items():
        pc["ok"]["BTC<50d"] = np.array([(not reg.get(int(d), True)) if int(d) in reg else False for d in pc["dd"]])
    thr, trend, bn, brd, lim, stop = P1.KEY_S1; tr = []
    for coin, pc in Pp.items():
        ent = (pc["rsi"] > thr) & ~np.isnan(pc["rsi"])
        tr += P1.eng(pc, ent, pc["ok"][bn] & pc["brd"], lim, stop)
    return long_tk, short_book(tr), reg


def main():
    for option, label in (("U", "업비트 BTC(원화) 50일선 하나로 롱·숏 모두"), ("B", "바이낸스 BTC(USDT) 50일선 하나로 롱·숏 모두")):
        lg, sh, reg = run(option)
        P.table(lg, sh, "regime = " + label)
        t0 = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp()); t1 = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp())
        both = 0; peak = 0.0
        for t in range(t0, t1, 86400):
            a = sum(.25 for x in lg if x["t0"] <= t < x["t1"]); b = sum(.25 for x in sh if x["t0"] <= t < x["t1"])
            both += (a > 0 and b > 0); peak = max(peak, a + b)
        print("롱·숏 포지션을 동시에 가진 날 %d일, 한 시점 최대 투입 시드의 %.0f%% = %s원" % (both, 100 * peak, format(round(peak * P.SEED), ",")))


if __name__ == "__main__":
    main()
