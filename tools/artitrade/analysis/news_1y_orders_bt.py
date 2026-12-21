"""Owner 12-22: GEM's one-year buy list (20261222_1Y_FULL_BUY_DIRECTIVE) with 500,000 won per stock, at most 4 held, compounding,
the whole position sold at the target, costs taken off, and the highest price of the 7 trading days after each sale.

argv: <krx dir> <flow_hist dir> <flow_long dir> <shares.json> <all_codes.json> <out.json>
Daily bars up to 2026-12-21 (the last day is fetched once from Naver). The 5-minute flash break of the directive cannot be judged on daily bars.
Orders without a date (theme stories) are run apart, from the first trading day of their window: that choice is made with hindsight.
"""
import json
import pathlib
import re
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import news_gem006_bt as E          # noqa: E402
import news_exit_entry_study as S   # noqa: E402
import news_five_axis_bt as B       # noqa: E402
P, G = B.P, B.G
FEE, TAX, SLIP = B.FEE, B.TAX, B.SLIP
SEED, SLOTS = 2_000_000, 4

DATED = """20251222 267260 A|20260116 097230 B|20260204 089030 B|20260227 005960 B|20260310 277880 B|20260312 028260 A|20260331 322000 A|20260409 042660 A
20260410 187870 B|20260504 077500 A|20260519 323280 B|20260604 122640 A|20260605 375500 B|20260701 025950 B|20260702 089790 A|20260713 052860 A
20260724 307950 A|20260821 034020 A|20260825 159010 A|20260908 003070 B|20260923 064350 A|20261002 189330 B|20261008 005930 S|20261120 053610 B
20261209 025560 B|20261210 042660 A|20261210 117730 B|20261221 086390 S|20261221 012630 A|20261221 136540 A|20261221 031510 B"""
UNDATED = "000660 S|042700 S|277810 S|000390 B|196170 A|195940 A|066570 A|373220 A|006400 A"
DATED = [tuple(x.split()) for x in DATED.replace("\n", "|").split("|")]
UNDATED = [("20260102",) + tuple(x.split()) for x in UNDATED.split("|")]


def add_last_day(data, codes, market, day="20261221"):
    """Append the day from Naver's daily chart, only when the day before agrees with the file (within 1 %)."""
    got = []
    for c in sorted(set(codes) | {"005930"}):
        if c not in data.bars or data.bars[c][-1][0] >= day:
            continue
        url = f"https://fchart.stock.naver.com/siseJson.naver?symbol={c}&requestType=1&startTime=20261214&endTime={day}&timeframe=day"
        try:
            text = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8", "replace")
            rows = {m[0]: tuple(float(x) for x in m[1:]) for m in re.findall(r'\["(\d{8})",\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)', text)}
        except Exception:
            rows = {}
        time.sleep(0.3)
        last = data.bars[c][-1]
        if day in rows and rows[day][0] and last[0] in rows and abs(rows[last[0]][3] / last[4] - 1) < 0.01:
            data.index[c][day] = len(data.bars[c])
            data.bars[c].append((day,) + rows[day])
            got.append(c)
    if "005930" in got:
        data.days.append(day)
    return got


def plan(data, code, i, grade):
    bars = data.bars[code][max(0, i - 159):i + 1]
    x = S.pieces(data, code, i)
    anchor = P.anchor_candle(bars)
    vwap = anchor and P.vwap_since(bars, anchor["date"])
    cands = x["cands"] + ([(vwap, vwap)] if vwap else [])
    c, a = x["c"], x["a"]
    lo, hi = (c * (1 + p / 100) for p in E.BAND[grade])
    inside = [q for q in cands if lo <= q[0] <= hi]
    if inside:
        price, support = max(inside, key=lambda q: q[0])
    else:
        price = min((x["o"] + c) / 2, c - 0.5 * a)
        support = price
    limit = G.round_down_to_tick(price)
    stop = min(min(support, x["low0"], x["o"]) - 0.5 * a, limit - 1.5 * a)
    stop = G.round_down_to_tick(max(stop, limit * 0.90))
    pl = {"limit": limit, "stop": stop, "atr": a, "zones": x["zones"], "skip": "CAPPED_STOP_INSIDE_ATR" if limit - stop < 1.0 * a else ""}
    pl["target"] = target_of(pl, limit, stop)
    return pl


def target_of(pl, entry, stop):
    above = [z for z in pl["zones"] if z > entry]
    return G.round_down_to_tick(max(entry + 2 * pl["atr"], entry + 1.5 * (entry - stop), min(above) * 0.985 if above else 0))


def trade(data, code, i, pl):
    rows = data.bars[code]
    limit, stop, a = pl["limit"], pl["stop"], pl["atr"]
    for d in range(i + 1, min(i + 6, len(rows))):
        o, low = rows[d][1], rows[d][3]
        if o < limit or low < limit:
            fill_i, entry = d, (o if o < limit else limit)
            break
    else:
        return None
    if entry - stop < 1.0 * a:
        stop = G.round_down_to_tick(max(entry - 1.5 * a, entry * 0.90))
    target = target_of(pl, entry, stop)
    leg = None
    for d in range(fill_i, len(rows)):
        day, o, h, low, c, v = rows[d]
        later = d > fill_i
        if low <= stop:
            leg = (day, (min(o, stop) if later else min(entry, stop)) * (1 - SLIP), "STOP")
        elif later and h >= target and h > target:
            leg = (day, max(o, target), "TARGET")
        elif later:
            avg20 = sum(r[5] for r in rows[d - 20:d]) / 20
            wick = (h - max(o, c)) / (h - low) if h > low else 0
            rsi = P.rsi([r[4] for r in rows[d - 25:d + 1]], 20)
            why = ""
            if c / entry - 1 >= 0.10 and wick >= 0.5 and v >= 1.5 * avg20 and rsi is not None and rsi >= 70:
                why = "CLIMAX"
            elif d - fill_i >= 3 and max(r[2] for r in rows[d - 2:d + 1]) <= max(r[2] for r in rows[fill_i:d - 2]) and v < 0.5 * sum(r[5] for r in rows[d - 5:d]) / 5:
                why = "DEAD_MOMENTUM"
            elif d - fill_i >= 7:
                why = "TIME"
            if why:
                leg = (day, c * (1 - SLIP), why)
        if leg:
            break
    held = leg is None
    if held:
        leg = (rows[-1][0], rows[-1][4], "HELD")
    return {"code": code, "fill_day": rows[fill_i][0], "fill": entry, "exit_day": leg[0], "exit": leg[1], "why": leg[2], "held": held, "stop": stop, "target": target}


def account(data, trades, start):
    by_day = {}
    for t in trades:
        by_day.setdefault(t["fill_day"], []).append(t)
    cash, held, done, skipped, peak, mdd = float(SEED), [], [], [], SEED, 0.0
    for day in [d for d in data.days if d >= start]:
        equity = cash + sum(h["qty"] * h["mark"] for h in held)
        for t in by_day.get(day, []):
            if len(held) >= SLOTS or any(h["t"]["code"] == t["code"] for h in held):
                skipped.append((t["code"], t["fill_day"], "FULL_OR_HELD"))
                continue
            qty = int(min(equity / SLOTS, cash) // (t["fill"] * (1 + FEE)))
            if qty < 1:
                skipped.append((t["code"], t["fill_day"], "ONE_SHARE_OVER_SLOT"))
                continue
            cash -= qty * t["fill"] * (1 + FEE)
            held.append({"t": t, "qty": qty, "mark": t["fill"]})
        for h in list(held):
            t, q = h["t"], h["qty"]
            if not t["held"] and t["exit_day"] == day:
                cash += q * t["exit"] * (1 - FEE - TAX)
                done.append(dict(t, qty=q, net=q * (t["exit"] * (1 - FEE - TAX) - t["fill"] * (1 + FEE)), gross=q * (t["exit"] - t["fill"])))
                held.remove(h)
                continue
            j = data.index[t["code"]].get(day)
            if j is not None:
                h["mark"] = data.bars[t["code"]][j][4]
        eq = cash + sum(h["qty"] * h["mark"] for h in held)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    for h in held:                                                  # still held: marked at the last close, selling costs taken off
        t, q, px = h["t"], h["qty"], h["mark"]
        done.append(dict(t, qty=q, exit=px, net=q * (px * (1 - FEE - TAX) - t["fill"] * (1 + FEE)), gross=q * (px - t["fill"])))
    return done, skipped, round(mdd * 100, 1)


def run(data, orders):
    trades, notes = [], []
    for day, code, grade in orders:
        rows = data.bars.get(code)
        i = data.index.get(code, {}).get(day)
        if i is None:
            i = next((k for k, r in enumerate(rows or []) if r[0] >= day), None)
        if i is None or i < 130:
            notes.append((day, code, "NO_DATA", None))
            continue
        if rows[i][4] / rows[i - 1][4] - 1 > 0.20:
            notes.append((day, code, "T0_UP_OVER_20PCT", None))
            continue
        pl = plan(data, code, i, grade)
        if pl["skip"]:
            notes.append((day, code, pl["skip"], pl))
            continue
        if i + 1 >= len(rows):
            notes.append((day, code, "NOT_STARTED", pl))
            continue
        t = trade(data, code, i, pl)
        if t:
            trades.append(dict(t, event_day=day))
        else:
            notes.append((day, code, "NOT_FILLED" if len(rows) - 1 - i >= 5 else "WAITING", pl))
    done, skipped, mdd = account(data, sorted(trades, key=lambda t: t["fill_day"]), min(d for d, _, _ in orders))
    for t in done:
        if not t["held"]:
            j = data.index[t["code"]][t["exit_day"]]
            after = data.bars[t["code"]][j + 1:j + 8]
            if after:
                best = max(after, key=lambda r: r[2])
                t["after_high"], t["after_day"], t["after_n"] = best[2], best[0], len(after)
                t["after_pct"] = round((best[2] / t["exit"] - 1) * 100, 1)
    return {"trades": done, "skipped": skipped, "mdd_pct": mdd, "net": int(round(sum(t["net"] for t in done))), "gross": int(round(sum(t["gross"] for t in done))),
            "notes": [{"day": d, "code": c, "why": w, "limit": p and p["limit"], "stop": p and p["stop"], "target": p and p["target"]} for d, c, w, p in notes]}


def main(argv):
    data = B.Data(*argv[1:5])
    market = json.loads(pathlib.Path(argv[5]).read_text())
    got = add_last_day(data, [c for _, c, _ in DATED + UNDATED], market)
    out = {"added_1221": got, "last_day": data.days[-1], "dated": run(data, DATED), "undated": run(data, UNDATED)}
    pathlib.Path(argv[6]).write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
