"""2026-12-05 (owner: 'the shorts must be tested on Bybit perpetuals WITH funding, not on Upbit prices'). Bybit's own funding history and kline API answer 403 from this environment (CloudFront geo block); public.bybit.com holds only tick files (BTCUSDT = 393 MB per day) and old MT4 klines (to 2024),
so for two years x 60 coins the closest complete public source is the Binance USDT-M perpetual (same mechanism: 8-hour funding, 0.01 % interest component): data.binance.vision monthly files, 1-hour klines (with taker-buy volume) and the realised funding rate of every 8 h.
Writes <WORK2>/perp/<COIN>_1h.json = [[t, o, h, l, c, quote_vol, taker_buy_quote], ...] and <WORK2>/perp/<COIN>_fund.json = [[t, rate], ...]. Env ARTITRADE_ANALYSIS_WORK2 (default /tmp/claude-0/ana2y). Args: first month (default 2024-09)."""
import os, sys, io, json, time, zipfile, csv, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor
W2 = os.environ.get("ARTITRADE_ANALYSIS_WORK2", "/tmp/claude-0/ana2y")
BASE = "https://data.binance.vision/data/futures/um/monthly/%s/%s/%s"


def get(u):
    for k in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(u), timeout=30).read()
        except Exception as e:
            if "404" in str(e):
                return None
            time.sleep(1 + k)
    return None


def months(first, last):
    y, m = map(int, first.split("-")); out = []
    while (y, m) <= last:
        out.append("%d-%02d" % (y, m)); m += 1
        if m == 13:
            y += 1; m = 1
    return out


def rows_of(zbytes):
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    return list(csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))))


def job(coin, first):
    os.makedirs(os.path.join(W2, "perp"), exist_ok=True)
    f1 = os.path.join(W2, "perp", coin + "_1h.json"); f2 = os.path.join(W2, "perp", coin + "_fund.json")
    if os.path.exists(f1) and os.path.exists(f2):
        return coin, "have"
    now = dt.datetime.now(dt.timezone.utc)
    for sym in (coin + "USDT", "1000" + coin + "USDT"):
        k1 = []; fund = []; ok = False
        for mo in months(first, (now.year, now.month - 1 if now.month > 1 else 12)):
            b = get(BASE % ("klines", sym + "/1h", "%s-1h-%s.zip" % (sym, mo)))
            if b is None:
                continue
            ok = True
            for r in rows_of(b):
                if r and r[0].isdigit():
                    k1.append([int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7]), float(r[10])])
            fb = get(BASE % ("fundingRate", sym, "%s-fundingRate-%s.zip" % (sym, mo)))
            if fb is not None:
                for r in rows_of(fb):
                    if r and r[0].isdigit():
                        fund.append([int(r[0]) // 1000, float(r[2])])
        if ok:
            json.dump({"symbol": sym, "rows": k1}, open(f1, "w")); json.dump(fund, open(f2, "w"))
            return coin, "%s %d bars %d funding" % (sym, len(k1), len(fund))
    return coin, "no perp"


def main(first):
    coins = sorted(f[:-5] for f in os.listdir(os.path.join(W2, "binance1h")) if f.endswith(".json"))
    with ThreadPoolExecutor(8) as ex:
        for c, s in ex.map(lambda c: job(c, first), coins):
            print(c, s, flush=True)
    print("PERP_DONE", flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2024-09")
