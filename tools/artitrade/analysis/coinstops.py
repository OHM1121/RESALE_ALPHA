"""Coin stop exits, buy hour / weekday, market score at buy, and held-exit blocks (owner 2026-12-11, items A-D).
Universe = what the export holds after the 2026-12-04 ledger reset: coin MA wallet + coin MarketTrend wallet (closed positions).
Reads the restored export read-only (ARTITRADE_LEDGER_ROOT); A needs public Upbit candles (reuses lossreturn.candles).
Usage: ARTITRADE_LEDGER_ROOT=<restored export> python3 coinstops.py out.json
"""
import os, sys, json, re, time, random, sqlite3, datetime as dt, statistics as st, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lossreturn as LR

ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger")
KST = dt.timezone(dt.timedelta(hours=9))
ts = lambda s: dt.datetime.fromisoformat(s).timestamp()


def ro(f):
    c = sqlite3.connect("file:" + os.path.join(ROOT, f) + "?mode=ro&immutable=1", uri=True)
    c.row_factory = sqlite3.Row
    return c


def load():
    P = []
    m = ro("coin/ma_epoch_v067/upbit_paper.sqlite3")
    for p in m.execute("select * from positions order by id"):
        sj = json.loads(m.execute("select state_json from ma_v067_positions where position_id=?", (p["id"],)).fetchone()[0])
        ex = [dict(e) for e in m.execute("select at,side,qty,price,net_pnl,reason,fees from executions where position_id=? order by at", (p["id"],))]
        P.append(dict(strat="MA", id=p["id"], market=p["market"], tf=p["tf"], entry=float(p["entry"]), target=float(p["target"]),
                      entry_at=p["entry_at"], score=sj.get("market_score_at_buy"), ex=ex))
    t = ro("coin/trend/market_trend_wallet_v054.sqlite3")
    for p in t.execute("select * from positions order by id"):
        j = json.loads(p["payload"])
        ex = [dict(e) for e in t.execute("select at,side,qty,price,net_pnl,reason,fees from executions where position_id=? order by at", (p["id"],))]
        P.append(dict(strat="MT", id=p["id"], market=p["symbol"], tf=p["tf"], entry=float(p["entry"]), target=float(j.get("target1") or 0),
                      entry_at=p["entry_at"], score=j.get("market_score_at_buy"), ex=ex))
    for p in P:
        sells = [e for e in p["ex"] if e["side"] == "SELL"]
        p["sells"] = sells
        p["pnl"] = sum(float(e["net_pnl"]) for e in p["ex"])
        p["invested"] = p["entry"] * sum(float(e["qty"]) for e in p["ex"] if e["side"] == "BUY")
        p["t0"] = ts(p["entry_at"])
        p["t1"] = ts(sells[-1]["at"]) if sells else None
        p["hit_first"] = bool(p["target"]) and any(float(e["price"]) >= p["target"] * 0.995 for e in sells)
    return [p for p in P if p["sells"]]


def stop_sales(P):
    out = []
    for p in P:
        for e in p["sells"]:
            px = float(e["price"])
            if px < p["entry"] and ("STOP" in e["reason"] or "HOLD_EXPIRY" in e["reason"] or "DEADLINE" in e["reason"]):
                out.append((p, e))
    return out


def part_a(P):
    now = int(time.time())
    rows = []
    for p, e in stop_sales(P):
        xt = ts(e["at"]); px = float(e["price"]); end = min(int(xt) + 168 * 3600, now)
        cs = [(t, h, l) for t, (h, l) in LR.candles(p["market"], int(xt) - 300, end) if xt <= t < end]
        ret = next(((t, h) for t, h, l in cs if h >= p["entry"]), None)
        tgt = next(((t, h) for t, h, l in cs if p["target"] and h >= p["target"]), None)
        rows.append(dict(strat=p["strat"], tf=p["tf"], market=p["market"], entry=p["entry"], exit=px, exit_at=e["at"], reason=e["reason"],
                         target=p["target"], returned=bool(ret), hours=((ret[0] - xt) / 3600 if ret else None),
                         return_at=(dt.datetime.fromtimestamp(ret[0], KST).isoformat(timespec="minutes") if ret else None),
                         target_reached=bool(tgt), target_hours=((tgt[0] - xt) / 3600 if tgt else None),
                         coverage_h=((cs[-1][0] + 300 - xt) / 3600 if cs else 0.0), depth_pct=(px / p["entry"] - 1) * 100))
    return rows


def perm_p(vals, idx, trials=20000):
    obs = sum(vals[i] for i in idx); k = len(idx); rnd = random.Random(7); lo = hi = 0
    for _ in range(trials):
        s = sum(rnd.sample(vals, k))
        lo += s <= obs; hi += s >= obs
    return min(1.0, 2 * min(lo, hi) / trials)


def bucket_table(P, key):
    P = sorted(P, key=lambda p: p["t0"]); half = len(P) // 2; vals = [p["pnl"] for p in P]; B = collections.defaultdict(list)
    for i, p in enumerate(P):
        B[key(p)].append(i)
    rows = []
    for k in sorted(B):
        idx = B[k]; v = [vals[i] for i in idx]
        rows.append(dict(bucket=k, n=len(idx), wins=sum(x > 0 for x in v), pnl=round(sum(v)), gave_up=round(sum(x for x in v if x > 0)),
                         avoided=round(-sum(x for x in v if x < 0)), net_change=round(-sum(v)),
                         first_half=round(sum(vals[i] for i in idx if i < half)), second_half=round(sum(vals[i] for i in idx if i >= half)),
                         p=round(perm_p(vals, idx), 3) if 0 < len(idx) < len(vals) else None))
    return rows


def part_c(P):
    bins = [("<=-20", -1e9, -20), ("-20~-10", -20, -10), ("-10~0", -10, 0), ("0~10", 0, 10), ("10~20", 10, 20), (">=20", 20, 1e9)]
    rows = []
    for name, a, b in bins:
        S = [p for p in P if p["score"] is not None and a <= float(p["score"]) < b]
        if not S:
            rows.append(dict(bin=name, n=0)); continue
        rows.append(dict(bin=name, n=len(S), win=sum(p["pnl"] > 0 for p in S), mean_won=round(st.mean(p["pnl"] for p in S)),
                         mean_pct=round(st.mean(p["pnl"] / p["invested"] * 100 for p in S if p["invested"]), 2),
                         first_target=sum(p["hit_first"] for p in S), pnl=round(sum(p["pnl"] for p in S))))
    Ps = sorted([p for p in P if p["score"] is not None], key=lambda p: p["t0"]); half = len(Ps) // 2
    filt = []
    for X in (-20, -10, 0, 10, 20):
        R = [p for p in Ps if float(p["score"]) <= X]
        Rh = [p for i, p in enumerate(Ps) if float(p["score"]) <= X and i < half]; Rl = [p for i, p in enumerate(Ps) if float(p["score"]) <= X and i >= half]
        filt.append(dict(rule="no buy at score <= %d" % X, removed=len(R), gave_up=round(sum(p["pnl"] for p in R if p["pnl"] > 0)),
                         avoided=round(-sum(p["pnl"] for p in R if p["pnl"] < 0)), net_change=round(-sum(p["pnl"] for p in R)),
                         first_half=round(-sum(p["pnl"] for p in Rh)), second_half=round(-sum(p["pnl"] for p in Rl))))
        R = [p for p in Ps if float(p["score"]) >= X]
        Rh = [p for i, p in enumerate(Ps) if float(p["score"]) >= X and i < half]; Rl = [p for i, p in enumerate(Ps) if float(p["score"]) >= X and i >= half]
        filt.append(dict(rule="no buy at score >= %d" % X, removed=len(R), gave_up=round(sum(p["pnl"] for p in R if p["pnl"] > 0)),
                         avoided=round(-sum(p["pnl"] for p in R if p["pnl"] < 0)), net_change=round(-sum(p["pnl"] for p in R)),
                         first_half=round(-sum(p["pnl"] for p in Rh)), second_half=round(-sum(p["pnl"] for p in Rl))))
    return rows, filt, len(Ps)


def part_d(P):
    m = ro("coin/ma_epoch_v067/upbit_paper.sqlite3")
    blocks = collections.defaultdict(list)
    for r in m.execute("select at,message from issues where code='MA_V014_HELD_EXIT_BLOCK'"):
        mk = r["message"].split()[0]; blocks[mk].append((ts(r["at"]), r["message"].split()[1]))
    res = []
    for p in [x for x in P if x["strat"] == "MA"]:
        bl = [b for b in blocks.get(p["market"], []) if p["t0"] <= b[0] <= p["t1"]]
        row = dict(id=p["id"], market=p["market"], blocks=len(bl), kinds=dict(collections.Counter(k for t, k in bl)), exits=[])
        for e in p["sells"]:
            xt = ts(e["at"]); pre = sorted(t for t, k in blocks.get(p["market"], []) if xt - 7200 <= t <= xt)
            if not pre:
                continue
            b0 = pre[0]
            r = m.execute("select cast(last_price as real) lp from coin_trade_price_path where position_id=? and bucket_epoch=? and cast(last_price as real)>0",
                          (p["id"], int(b0 // 300))).fetchone()
            if not r:
                continue
            px = float(e["price"]); q = float(e["qty"])
            row["exits"].append(dict(reason=e["reason"], first_block=dt.datetime.fromtimestamp(b0, KST).isoformat(timespec="minutes"), minutes_before_exit=round((xt - b0) / 60, 1),
                                     price_at_block=r["lp"], exit_price=px, diff_pct=round((r["lp"] / px - 1) * 100, 2), cost_won=round((r["lp"] - px) * q), n_blocks=len(pre)))
        res.append(row)
    # entry-side: non-INFO rows of the same coin in the 30 minutes before the buy
    ent = []
    for p in [x for x in P if x["strat"] == "MA"]:
        rows = [r for r in m.execute("select code,severity from issues where at>=? and at<? and message like ?",
                                     (dt.datetime.fromtimestamp(p["t0"] - 1800, KST).isoformat(), dt.datetime.fromtimestamp(p["t0"], KST).isoformat(), p["market"] + "%"))
                if r["severity"] != "INFO"]
        ent.append(dict(id=p["id"], pnl=p["pnl"], n=len(rows), codes=dict(collections.Counter(r["code"] for r in rows))))
    return res, ent


def main(out):
    P = load()
    res = dict(n=len(P), by=dict(collections.Counter(p["strat"] for p in P)))
    res["A"] = part_a(P)
    res["B_hour"] = bucket_table(P, lambda p: dt.datetime.fromtimestamp(p["t0"], KST).hour)
    res["B_2h"] = bucket_table(P, lambda p: "%02d-%02d" % ((dt.datetime.fromtimestamp(p["t0"], KST).hour // 2) * 2, (dt.datetime.fromtimestamp(p["t0"], KST).hour // 2) * 2 + 2))
    res["B_wd"] = bucket_table(P, lambda p: "월화수목금토일"[dt.datetime.fromtimestamp(p["t0"], KST).weekday()])
    res["C_bins"], res["C_filters"], res["C_n"] = part_c(P)
    res["D_exits"], res["D_entry"] = part_d(P)
    res["positions"] = [dict(strat=p["strat"], id=p["id"], market=p["market"], tf=p["tf"], pnl=round(p["pnl"]), score=p["score"], hit_first=p["hit_first"], entry_at=p["entry_at"]) for p in P]
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1, default=str)
    return res


if __name__ == "__main__":
    r = main(sys.argv[1])
    print("positions", r["n"], r["by"], "stop sales", len(r["A"]))
