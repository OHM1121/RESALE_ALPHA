"""2026-12-05 (owner: "Bybit reference bought ~10 coins last night, why does the Upbit reference have no waiting order, no holding, no fill?"):
for every Bybit shadow signal, the SAME bar of the same coin on Upbit KRW: does the unchanged d_upbit.ref_features pass on Upbit's candles, and if not, why
(d_upbit.reference_rejection_reason); then the extra Upbit queue filters the shadow never applies (5m range >= 2 %, upper-wick gate), the 30m / 60m pause and the
market-score rule (until 1.2.8). Public Upbit candles; vendor engine on PYTHONPATH. Args: shadow jsonl."""
import sys, json, time, urllib.request, datetime as dt
from decimal import Decimal
import d_upbit
import bybit_public_v108 as B

UTC = dt.timezone.utc
UNIT = {"5m": 5, "30m": 30, "60m": 60}
N = {"5m": 320, "30m": 130, "60m": 150, "day": 160}
STEP = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}


def get(u):
    for i in range(4):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=20).read())
        except Exception:
            time.sleep(1 + i)
    return []


def upbit_bars(market, frame, end):
    path = "days" if frame == "day" else "minutes/%d" % UNIT[frame]
    out, to = {}, end
    while len(out) < N[frame]:
        d = get("https://api.upbit.com/v1/candles/%s?market=%s&count=200&to=%s" % (path, market, to.strftime("%Y-%m-%dT%H:%M:%SZ")))
        time.sleep(0.12)
        if not d:
            break
        for c in d:
            s = dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00")
            out[s] = {"start": s, "open": Decimal(str(c["opening_price"])), "high": Decimal(str(c["high_price"])), "low": Decimal(str(c["low_price"])),
                      "close": Decimal(str(c["trade_price"])), "volume": Decimal(str(c["candle_acc_trade_volume"]))}
        to = min(out) if out else to
        if len(d) < 200:
            break
    return [out[k] for k in sorted(out) if k + dt.timedelta(seconds=STEP[frame]) <= end][-N[frame]:]


def main(path):
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    sig = {r["id"]: r for r in rows if r["ev"] == "signal"}
    fills = {r["id"] for r in rows if r["ev"] == "fill"}
    for sid, s in sorted(sig.items(), key=lambda kv: kv[1]["at"]):
        if sid not in fills or s["kind"] != "reference":
            continue
        base = s["symbol"][:-4].replace("1000", "")
        market = "KRW-" + base
        ref = dt.datetime.fromisoformat(s["ref_at"])
        end = ref + dt.timedelta(seconds=STEP[s["frame"]])
        bars = upbit_bars(market, s["frame"], end)
        if not bars:
            print("%-14s %-4s %s  Upbit: no KRW market" % (s["symbol"], s["frame"], s["at"][:16])); continue
        tick = B.infer_tick(bars)
        try:
            rec = d_upbit.ref_features(bars, s["frame"], market, tick, end)
        except Exception as exc:
            rec = None
        why = None
        if not rec:
            try:
                why = d_upbit.reference_rejection_reason(bars, s["frame"], tick, end)
            except Exception as exc:
                why = "ERR " + type(exc).__name__
        extra = []
        if rec:
            f = rec.get("features", {})
            if s["frame"] == "5m" and not d_upbit.CoinLedger._enough_5m_range(f):
                extra.append("5m range < 2 %")
            try:
                g = d_upbit.CoinLedger._original_reference_gate(f, s["frame"])
                if g.get("status") == "EXCLUDED":
                    extra.append("upper-wick gate")
            except Exception:
                pass
        print("%-14s %-4s %s  Upbit %-10s %s %s" % (s["symbol"], s["frame"], s["at"][:16], market, "PASS" if rec else "no reference bar: %s" % why, ("| queue filters: " + ", ".join(extra)) if extra else ""))


if __name__ == "__main__":
    main(sys.argv[1])
