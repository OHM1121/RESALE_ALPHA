"""2026-12-06 (owner: 'apply the liquidity limit that is set in our program'): the program scans the top 50 coins by 24h KRW trading value among all Upbit KRW markets (coin_universe_v0800.MARKET_LIMIT = 50). To rank the research coins like the program, this fetches the DAILY candles (turnover = candle_acc_trade_price, UTC day = 09:00 KST) of every KRW market currently listed, from 2023-12-01 to today, into <WORK2>/dayall/<market>.json = [[day_utc, acc_trade_price_krw], ...]. Delisted markets are not included (survivorship). Env ARTITRADE_ANALYSIS_WORK2 (default /tmp/claude-0/ana3y)."""
import os, sys, json, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetchedgev as FU
W2 = os.environ.get("ARTITRADE_ANALYSIS_WORK2", "/tmp/claude-0/ana3y")


def one(m):
    f = os.path.join(W2, "dayall", m + ".json")
    if os.path.exists(f):
        return m, "have"
    out = {}; to = None; stop = dt.datetime(2023, 12, 1, tzinfo=dt.timezone.utc)
    while True:
        u = "https://api.upbit.com/v1/candles/days?market=%s&count=200" % m + ("&to=" + to if to else "")
        d = FU.get(u); time.sleep(0.12)
        if not d:
            break
        for c in d:
            t = int(dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00").timestamp()) // 86400
            out[t] = [t, c["candle_acc_trade_price"]]
        oldest = min(c["candle_date_time_utc"] for c in d)
        if dt.datetime.fromisoformat(oldest + "+00:00") <= stop or len(d) < 200:
            break
        to = oldest + "Z"
    os.makedirs(os.path.dirname(f), exist_ok=True)
    json.dump([out[k] for k in sorted(out)], open(f + ".tmp", "w")); os.replace(f + ".tmp", f)
    return m, "%d days" % len(out)


def main():
    mk = FU.get("https://api.upbit.com/v1/market/all?isDetails=false")
    krw = sorted(x["market"] for x in mk if x["market"].startswith("KRW-"))
    print("KRW markets", len(krw), flush=True)
    with ThreadPoolExecutor(5) as ex:
        for m, s in ex.map(one, krw):
            print(m, s, flush=True)
    print("ALLKRW_DONE", flush=True)


if __name__ == "__main__":
    main()
