"""2026-12-05 (owner: "pull the last 2 years"): Upbit 60-min candles and Binance 1-h klines (taker buy volume) for the coins of the dump + takeover study, ~800 days back, into a separate work dir <WORK2>/edge/60m, <WORK2>/binance1h
(+ spread.json copied from the 5-month work dir). Env ARTITRADE_ANALYSIS_WORK2 (default /tmp/claude-0/ana2y), ARTITRADE_ANALYSIS_WORK. Args: days (default 800), markets..."""
import os, sys, json, time, shutil, datetime as dt
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetchedgev as FU
import fetchbinance as FB
W1 = os.environ.get("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana")
W2 = os.environ.get("ARTITRADE_ANALYSIS_WORK2", "/tmp/claude-0/ana2y")


def job(m, days):
    os.makedirs(os.path.join(W2, "edge", "60m"), exist_ok=True); os.makedirs(os.path.join(W2, "binance1h"), exist_ok=True)
    f = os.path.join(W2, "edge", "60m", m + ".json")
    if not os.path.exists(f):
        rows = FU.fetch(m, 60, days)
        json.dump(rows, open(f + ".tmp", "w")); os.replace(f + ".tmp", f)
    coin = m[4:]
    g = os.path.join(W2, "binance1h", coin + ".json")
    if not os.path.exists(g):
        end = int(time.time() * 1000); t = end - days * 86400000; rows = []
        while t < end:
            d = FB.get("https://data-api.binance.vision/api/v3/klines?symbol=%sUSDT&interval=1h&startTime=%d&limit=1000" % (coin, t))
            if not d:
                break
            for k in d:
                rows.append([k[0] // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[7]), float(k[10])])
            t = d[-1][0] + 3600000
            if len(d) < 1000:
                break
        json.dump(rows, open(g + ".tmp", "w")); os.replace(g + ".tmp", g)
    return m


def main(days, markets):
    os.makedirs(os.path.join(W2, "edge"), exist_ok=True)
    shutil.copy(os.path.join(W1, "edge", "spread.json"), os.path.join(W2, "edge", "spread.json"))
    with ThreadPoolExecutor(6) as ex:
        for m in ex.map(lambda m: job(m, days), markets):
            print("done", m, flush=True)
    print("FETCH2Y_DONE", flush=True)


if __name__ == "__main__":
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 800
    mk = sys.argv[2:] or ['KRW-AAVE', 'KRW-AVAX', 'KRW-BCH', 'KRW-BIGTIME', 'KRW-BTC', 'KRW-CFG', 'KRW-DOGE', 'KRW-ETH', 'KRW-EUL', 'KRW-LINK', 'KRW-NEAR', 'KRW-SOL', 'KRW-SUI', 'KRW-TAO', 'KRW-TRUMP', 'KRW-UNI', 'KRW-XRP', 'KRW-ZRO']
    main(days, mk)
