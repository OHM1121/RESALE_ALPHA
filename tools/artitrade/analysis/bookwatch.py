"""2026-12-05 (owner: "which spread / order-book patterns precede a rise?"): record-only live collector on PUBLIC Upbit data (no key, no order): every INTERVAL seconds the 15-level order book and the last trade
price of the liquid coins -> <WORK>/book/<day>.jsonl, one line per snapshot per coin: t_ms, market, bid1, ask1, spread_pct, depth_bid5 / depth_ask5 (KRW value of the 5 best levels), depth_bid15 / depth_ask15, imbalance5 = (bid5 - ask5)/(bid5 + ask5), last.
The app records only the best bid / ask (no sizes) and for about 1.5 hours of the export, so the order-book question needs its own data. Env: ARTITRADE_ANALYSIS_WORK. Args: minutes interval_seconds."""
import os, sys, json, time, urllib.request, datetime as dt
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())


def get(u):
    try:
        return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=10).read())
    except Exception:
        return None


def main(minutes, interval):
    markets = json.load(open(os.path.join(WORK, "edge", "markets.json")))[:40]
    folder = os.path.join(WORK, "book"); os.makedirs(folder, exist_ok=True)
    end = time.time() + minutes * 60
    q = ",".join(markets)
    while time.time() < end:
        t0 = time.time()
        ob = get("https://api.upbit.com/v1/orderbook?markets=" + q)
        tk = get("https://api.upbit.com/v1/ticker?markets=" + q)
        if ob and tk:
            last = {x["market"]: x["trade_price"] for x in tk}
            day = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
            with open(os.path.join(folder, day + ".jsonl"), "a") as fh:
                for o in ob:
                    u = o["orderbook_units"]
                    b5 = sum(x["bid_price"] * x["bid_size"] for x in u[:5]); a5 = sum(x["ask_price"] * x["ask_size"] for x in u[:5])
                    b15 = sum(x["bid_price"] * x["bid_size"] for x in u); a15 = sum(x["ask_price"] * x["ask_size"] for x in u)
                    b1, a1 = u[0]["bid_price"], u[0]["ask_price"]
                    fh.write(json.dumps({"t": o["timestamp"], "m": o["market"], "b1": b1, "a1": a1, "sp": 200 * (a1 - b1) / (a1 + b1), "b5": b5, "a5": a5, "b15": b15, "a15": a15,
                                         "im5": (b5 - a5) / (b5 + a5) if b5 + a5 else 0, "last": last.get(o["market"])}) + "\n")
        time.sleep(max(0.0, interval - (time.time() - t0)))


if __name__ == "__main__":
    main(float(sys.argv[1]), float(sys.argv[2]))
