"""2026-12-11 (owner: scenario learning on 3 years of Upbit candles). Resumable, rate-limited public-candle downloader, no keys.
Usage: upbit_fetch.py <out dir> <minutes: 1|5|...> <years> [markets file | ALL]
One file per coin: <out>/<unit>m/<MARKET>.csv  (utc_epoch,open,high,low,close,volume,value) oldest first once finished; a .part file holds the progress.
Limits: Upbit quotation API 10 requests/s per IP; this tool uses ~7/s and backs off on 429. Only markets listed NOW exist in the API (delisted coins are missing = survivorship bias, reported)."""
import csv, json, os, sys, threading, time, urllib.request, urllib.error, datetime as dt
from concurrent.futures import ThreadPoolExecutor

OUT, UNIT, YEARS = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
WHICH = sys.argv[4] if len(sys.argv) > 4 else "ALL"
RATE = 7.0
_lock = threading.Lock(); _next = [0.0]


def pace():
    with _lock:
        now = time.monotonic(); t = max(now, _next[0]); _next[0] = t + 1.0 / RATE
    if t > now: time.sleep(t - now)


def get(url):
    for attempt in range(8):
        pace()
        try:
            return json.loads(urllib.request.urlopen(url, timeout=20).read())
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(1.5 * (attempt + 1)); continue
            if e.code in (400, 404): return None
            time.sleep(1 + attempt)
        except Exception:
            time.sleep(1 + attempt)
    return None


def fetch_market(m):
    d = os.path.join(OUT, "%dm" % UNIT); os.makedirs(d, exist_ok=True)
    final, part = os.path.join(d, m + ".csv"), os.path.join(d, m + ".part")
    if os.path.exists(final): return m, "done"
    stop = dt.datetime.utcnow() - dt.timedelta(days=365 * YEARS)
    rows, to = [], None
    if os.path.exists(part):
        rows = [tuple(map(float, r)) for r in csv.reader(open(part))]
        if rows: to = dt.datetime.utcfromtimestamp(rows[-1][0])
    while True:
        url = "https://api.upbit.com/v1/candles/minutes/%d?market=%s&count=200" % (UNIT, m) + ("&to=" + to.strftime("%Y-%m-%dT%H:%M:%S") if to else "")
        data = get(url)
        if not data: break
        chunk = [(dt.datetime.strptime(c["candle_date_time_utc"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp(), c["opening_price"], c["high_price"], c["low_price"], c["trade_price"], c["candle_acc_trade_volume"], c["candle_acc_trade_price"]) for c in data]
        with open(part, "a", newline="") as f: csv.writer(f).writerows(chunk)
        rows += chunk
        oldest = dt.datetime.utcfromtimestamp(chunk[-1][0])
        to = oldest
        if oldest <= stop or len(data) < 200: break
    seen = {}; [seen.setdefault(r[0], r) for r in rows]
    out = sorted(seen.values())
    with open(final, "w", newline="") as f: csv.writer(f).writerows(out)
    if os.path.exists(part): os.replace(part, part + ".fin")
    return m, len(out)


if __name__ == "__main__":
    allm = get("https://api.upbit.com/v1/market/all?isDetails=false") or []
    markets = sorted(x["market"] for x in allm if x["market"].startswith("KRW-"))
    if WHICH != "ALL": markets = [m for m in open(WHICH).read().split() if m in markets]
    print("markets", len(markets), flush=True)
    done = 0
    with ThreadPoolExecutor(6) as ex:
        for m, n in ex.map(fetch_market, markets):
            done += 1; print(done, len(markets), m, n, flush=True)
