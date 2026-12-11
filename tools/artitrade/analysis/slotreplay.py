"""Slot-rotation replay for coin MA 30m (owner 2026-12-11): T-hour time exits (T = 18/24/27/30/33/36 h) and the entries the 10-position
limit blocked. R32: real fills and real candidates only. Hybrid replay: the 36 real positions keep their real exits (cut at T when the
first target is not reached); the 16 candidates blocked by POSITION_LIMIT are admitted when a slot is free at their time, the coin is not
held and the 1-minute candle of the creation minute touches the limit price (real limit orders live 15 s; fill model checked on the 57
non-blocked candidates). An admitted candidate pays the mean real P&L of positions that reached the first target when it reaches +3 % first,
otherwise the explicit T-exit / stop / 80 h price result on the fixed size. Not the live engine.
Usage: ARTITRADE_LEDGER_ROOT=<export> CACHE=<dir> python3 slotreplay.py out.json
"""
import os, sys, json, random, statistics as st, datetime as dt, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS
import rulesim as RS
import holdsim as HS
ROOT = os.environ.get("ARTITRADE_LEDGER_ROOT", "/tmp/artitrade_ledger"); CS.ROOT = ROOT; HS.ROOT = ROOT
KST = dt.timezone(dt.timedelta(hours=9)); MAXPOS = 10


def day(t):
    return dt.datetime.fromtimestamp(t, KST).strftime("%m-%d")


def boot_days(deltas_by_day, days_all, n=5000, seed=2):
    r = random.Random(seed); k = len(days_all); s = sorted(sum(deltas_by_day.get(days_all[r.randrange(k)], 0) for _ in range(k)) for _ in range(n))
    return [round(s[int(.025 * n)]), round(s[int(.975 * n)])]


def main(out, since=None, split="12-09"):
    split_ts = dt.datetime.strptime("2026-" + split, "%Y-%m-%d").replace(tzinfo=KST).timestamp()
    Pall = [p for p in HS.prep(CS.load()) if p["strat"] == "MA" and p["tf"] == "30m"]
    P = [p for p in Pall if since is None or p["t0"] >= since]   # evaluated sample; Pall (all real positions) still occupies slots
    m = CS.ro("coin/ma_epoch_v067/upbit_paper.sqlite3")
    cands = [dict(r) for r in m.execute("select c.id,c.market,c.created_at,c.limit_price,c.target,(select decision from candidate_decisions d where d.candidate_id=c.id and d.decision in ('BOUGHT','EXPIRED','POSITION_LIMIT','ALREADY_HELD','NO_CASH') order by d.at limit 1) dec from candidates c where c.tf='30m' and c.created_at>='2026-12-04T23:14' order by c.created_at")]
    cands = [c for c in cands if since is None or CS.ts(c["created_at"]) >= since]
    for c in cands:
        c["t"] = CS.ts(c["created_at"]); c["lim"] = float(c["limit_price"]); c["tg"] = float(c["target"])
        c["mins"] = RS.minutes(c["market"], int(c["t"]) - 60, int(c["t"]) + 90 * 3600)
        mm = next((x for x in c["mins"] if x[0] <= c["t"] < x[0] + 60), None)
        c["fill_pred"] = bool(mm and mm[2] <= c["lim"])
    # fill model check
    ok = [c for c in cands if c["dec"] in ("BOUGHT", "EXPIRED")]
    conf = collections.Counter((c["dec"], c["fill_pred"]) for c in ok)
    res = dict(n_candidates=len(cands), decisions=dict(collections.Counter(c["dec"] for c in cands)), fill_model=dict((f"{k[0]}|pred_fill={k[1]}", v) for k, v in conf.items()),
               fill_accuracy=round(sum(1 for c in ok if (c["dec"] == "BOUGHT") == c["fill_pred"]) / len(ok) * 100, 1) if ok else None,
               settings=dict(max_positions=MAXPOS, seed=2000000, per_position=200000, note="size = allocated / max positions, not compounding (cash 2,056,977 incl. realized 56,975)"))
    real_total = sum(p["pnl"] for p in P)
    winners = [p["pnl"] for p in P if p["t_first_h"] is not None]
    win_mean = st.mean(winners); win_hold = st.median([(p["t1"] - p["t0"]) / 3600 - p["t_first_h"] for p in P if p["t_first_h"] is not None])
    size = st.mean(p["invested"] for p in P)
    res.update(real_total=round(real_total), real_n=len(P), winner_mean=round(win_mean), size=round(size))
    blocked = [c for c in cands if c["dec"] == "POSITION_LIMIT"]
    res["blocked_n"] = len(blocked); res["blocked_fill_pred"] = sum(c["fill_pred"] for c in blocked)
    t_start = min(p["t0"] for p in P); t_end = max(p["t1"] for p in P); span_days = (t_end - t_start) / 86400
    days_all = sorted({day(p["t0"]) for p in P} | {day(c["t"]) for c in blocked})
    scen = []
    for T in (None, 18, 24, 27, 30, 33, 36):
        pos = []  # (t0, t_end, pnl, coin, delta, day, kind)
        for p in Pall:
            end, pnl = p["t1"], p["pnl"]
            if T and p["hold_h"] > T and not (p["t_first_h"] is not None and p["t_first_h"] < T):
                tt = p["t0"] + T * 3600; px = next((x[3] for x in p["mins"] if x[0] >= tt), None)
                if px is not None:
                    end = tt; pnl = RS.cf_net(p, p["q0"], px * (1 - RS.SLIP))
            pos.append(dict(t0=p["t0"], end=end, pnl=pnl, coin=p["market"], delta=pnl - p["pnl"], day=day(p["t0"]), kind="real", ft=p["t_first_h"], ev=(since is None or p["t0"] >= since)))
        adm = []; still = 0; nofill = 0; taken = []
        for c in blocked:
            t = c["t"]
            opn = [q for q in pos + adm if q["t0"] < t < q["end"]]
            if not c["fill_pred"]:
                nofill += 1; continue
            if len(opn) >= MAXPOS or any(q["coin"] == c["market"] for q in opn):
                still += 1; continue
            mins = [x for x in c["mins"] if x[0] >= t]
            fill_i = next((i for i, x in enumerate(mins) if x[2] <= c["lim"]), None)
            t_ft = next((x[0] for x in mins[fill_i + 1:] if x[1] >= c["tg"]), None) if fill_i is not None else None
            t_stop = next((x[0] for x in mins[fill_i + 1:] if x[2] <= c["lim"] * 0.85), None) if fill_i is not None else None
            tT = t + T * 3600 if T else None; t_exp = t + 80 * 3600
            cands_t = [("first", t_ft)] + [("stop", t_stop)] + ([("T", tT)] if T else []) + [("exp", t_exp)]
            kind, te = min(((k, v) for k, v in cands_t if v), key=lambda x: x[1])
            if kind == "first":
                pnl = win_mean; end = te + win_hold * 3600
            else:
                px = next((x[3] for x in mins if x[0] >= te), mins[-1][3]) * (1 - RS.SLIP) if kind != "stop" else c["lim"] * 0.85 * (1 - RS.SLIP)
                pnl = size * (px / c["lim"] - 1) - size * 2 * RS.FEE; end = te
            adm.append(dict(t0=t, end=end, pnl=pnl, coin=c["market"], delta=pnl, day=day(t), kind="admitted:" + kind, ft=None, cid=c["id"], ev=True))
        allp = [q for q in pos if q["ev"]] + adm
        pdays = sum(min(q["end"], t_end + 1) - q["t0"] for q in allp) / 86400
        total = sum(q["pnl"] for q in allp); delta = total - real_total
        by_day = collections.defaultdict(float)
        for q in allp:
            by_day[q["day"]] += q["delta"]
        ex1206 = sum(v for k, v in by_day.items() if k != "12-06")
        adm_dedupe = {}
        for q in adm:
            adm_dedupe.setdefault(q["coin"], q)
        dedupe_delta = sum(q["delta"] for q in pos if q["ev"]) + sum(q["pnl"] for q in adm_dedupe.values())
        pos_sorted = sorted([q["delta"] for q in allp if q["delta"] > 0], reverse=True)
        h1 = sum(q["delta"] for q in allp if q["t0"] < split_ts); h2 = sum(q["delta"] for q in allp if q["t0"] >= split_ts)
        scen.append(dict(T=T, filled=len(allp), admitted=len(adm), admitted_kinds=dict(collections.Counter(q["kind"] for q in adm)), blocked_remaining=still, no_fill=nofill,
                         total=round(total), net_vs_real=round(delta), position_days=round(pdays, 1), avg_concurrent=round(pdays / span_days, 2),
                         first_half=round(h1), second_half=round(h2), boot_day95=boot_days(by_day, days_all), episodes_days=sorted(k for k, v in by_day.items() if abs(v) > 1),
                         net_wo_best1=round(delta - (pos_sorted[0] if pos_sorted else 0)), net_wo_best2=round(delta - sum(pos_sorted[:2])), net_excl_1206=round(ex1206),
                         net_dedupe_coin=round(dedupe_delta),
                         adm_pnl=round(sum(q["pnl"] for q in adm)), intervals=[(round(q["t0"]), round(q["end"])) for q in pos + adm], real_part_delta=round(sum(q["delta"] for q in pos if q["ev"]))))
    res["scenarios"] = scen; res["span_days"] = round(span_days, 1); res["split"] = split
    res["real_days"] = sorted({day(p["t0"]) for p in P}); res["blocked_days"] = dict(collections.Counter(day(c["t"]) for c in blocked))
    tt = []
    for T in (18, 24, 27, 30, 33, 36):
        d = []; ch = 0; whip = 0
        for p in P:
            dd = 0.0
            if p["hold_h"] > T and not (p["t_first_h"] is not None and p["t_first_h"] < T):
                tm = p["t0"] + T * 3600; px = next((x[3] for x in p["mins"] if x[0] >= tm), None)
                if px is not None:
                    dd = RS.cf_net(p, p["q0"], px * (1 - RS.SLIP)) - p["pnl"]; ch += 1; whip += p["t_first_h"] is not None
            d.append(dd)
        pos_s = sorted((x for x in d if x > 0), reverse=True)
        h1 = sum(x for x, p in zip(d, P) if p["t0"] < split_ts); h2 = sum(x for x, p in zip(d, P) if p["t0"] >= split_ts)
        by = collections.defaultdict(float)
        for x, p in zip(d, P):
            by[day(p["t0"])] += x
        tt.append(dict(T=T, changed=ch, avoided=round(sum(x for x in d if x > 0)), gave_up=round(-sum(x for x in d if x < 0)), net=round(sum(d)), first_half=round(h1), second_half=round(h2),
                       boot_day95=boot_days(by, sorted(by)), whipsaw_n=whip, net_wo1=round(sum(d) - (pos_s[0] if pos_s else 0)), net_wo2=round(sum(d) - sum(pos_s[:2]))))
    res["t_table"] = tt
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1, default=str)
    return res


if __name__ == "__main__":
    since = None if len(sys.argv) < 3 or sys.argv[2] == "all" else dt.datetime.strptime("2026-" + sys.argv[2], "%Y-%m-%d").replace(tzinfo=KST).timestamp()
    r = main(sys.argv[1], since)
    print({k: r[k] for k in ("n_candidates", "decisions", "fill_model", "fill_accuracy", "settings", "real_total", "real_n", "winner_mean", "size", "blocked_n", "blocked_fill_pred", "span_days")})
    for s in r["scenarios"]:
        print(s)
