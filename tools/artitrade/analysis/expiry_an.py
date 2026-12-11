"""Analysis part of the 15-second expiry study (see expiry.py). Usage: python3 expiry_an.py out.json  (same env as expiry.py)"""
import os, sys, json, random, statistics as st, datetime as dt, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expiry as EX, rulesim as RS
KST = EX.KST
SINCE = dt.datetime(2026, 12, 6, tzinfo=KST).timestamp(); SPLIT = dt.datetime(2026, 12, 9, tzinfo=KST).timestamp()
WIN = 9400.0


def feats(o):
    t = o["t"]; L = o["L"]; w = o["w"]
    below = [x for x in w if x[1] <= L]
    o.update(n=len(w), n_below=len(below), minp=min((x[1] for x in w), default=None), first_off=(w[0][0] - t if w else None), pre_n=len(o["pre"]),
             first_below_off=(below[0][0] - t if below else None))
    return o


def classify(o):
    if o["n"] == 0:
        return "(c) no print in 15 s" + (" and none in the 60 s before" if o["pre_n"] == 0 else "")
    if o["n_below"] == 0:
        return "(a) price ran away: every print above the limit"
    return "(b) a print at or below the limit existed, still not filled"


def forward(o, fill_t, p):
    mins = RS.minutes(o["market"], int(o["t"]) - 60, int(o["t"]) + 90 * 3600)
    after = [x for x in mins if x[0] >= fill_t - 60]
    out, pct = "open 48h", ((after[-1][3] / p - 1) * 100 if after else 0)
    for x in after:
        if x[0] > fill_t + 48 * 3600:
            break
        if x[2] <= p * 0.85 and x[0] > fill_t:
            out, pct = "stop first", -15.0; break
        if x[1] >= o["tg"] and x[0] > fill_t:
            out, pct = "first target first", (o["tg"] / p - 1) * 100; break
    return out, pct


def est(o, p, out, pct, size, wmean):
    slip = (p / o["L"] - 1)
    if out == "first target first":
        return wmean - size * slip
    return size * (pct / 100) - size * 0.002 - size * slip


def boot(d, n=5000, seed=8):
    r = random.Random(seed); k = len(d); s = sorted(sum(d[r.randrange(k)] for _ in range(k)) for _ in range(n)); return [round(s[int(.025 * n)]), round(s[int(.975 * n)])]


def run(O, since, size, wmean):
    O = [feats(o) for o in O if since is None or o["t"] >= since]
    filled = [o for o in O if o["status"] == "BOUGHT"]; exp = [o for o in O if o["status"] == "EXPIRED"]
    res = dict(n=len(O), filled=len(filled), expired=len(exp))
    res["classes"] = dict(collections.Counter(classify(o) for o in exp))
    a = [o for o in exp if o["n"] and o["n_below"] == 0]
    res["escape"] = dict(n=len(a), ticks_median=round(st.median((o["minp"] - o["L"]) / o["tick"] for o in a), 1) if a and all(o["tick"] for o in a) else None,
                         pct_median=round(st.median((o["minp"] / o["L"] - 1) * 100 for o in a), 2) if a else None, first_print_off_median=round(st.median(o["first_off"] for o in a), 1) if a else None)
    res["model_fit"] = dict(filled_with_print_at_or_below=sum(1 for o in filled if o["n_below"]), filled=len(filled), expired_with_print_at_or_below=sum(1 for o in exp if o["n_below"]), expired=len(exp))
    res["compare"] = dict(filled_prints_15s_median=st.median(o["n"] for o in filled) if filled else None, expired_prints_15s_median=st.median(o["n"] for o in exp) if exp else None,
                          filled_pre60_median=st.median(o["pre_n"] for o in filled) if filled else None, expired_pre60_median=st.median(o["pre_n"] for o in exp) if exp else None,
                          filled_tick_pct_median=round(st.median(o["tick"] / o["L"] * 100 for o in filled if o["tick"]), 3) if filled else None, expired_tick_pct_median=round(st.median(o["tick"] / o["L"] * 100 for o in exp if o["tick"]), 3) if exp else None)
    def cf(name, fillfn):
        ex = []
        for o in exp:
            r = fillfn(o)
            if not r:
                continue
            ft, p = r; out, pct = forward(o, ft, p)
            ex.append(dict(id=o["id"], market=o["market"], t=o["t"], fill_p=p, slip_pct=(p / o["L"] - 1) * 100, out=out, pnl=est(o, p, out, pct, size, wmean)))
        d = [x["pnl"] for x in ex]; pos = sorted((x for x in d if x > 0), reverse=True)
        return dict(rule=name, extra=len(ex), slip_mean_pct=round(st.mean(x["slip_pct"] for x in ex), 3) if ex else None, slip_won=round(sum(size * x["slip_pct"] / 100 for x in ex)),
                    first=sum(x["out"] == "first target first" for x in ex), stop=sum(x["out"] == "stop first" for x in ex), open=sum(x["out"] == "open 48h" for x in ex),
                    net=round(sum(d)), h1=round(sum(x["pnl"] for x in ex if x["t"] < SPLIT)), h2=round(sum(x["pnl"] for x in ex if x["t"] >= SPLIT)),
                    wo1=round(sum(d) - (pos[0] if pos else 0)), wo2=round(sum(d) - sum(pos[:2])), boot=boot(d) if len(d) >= 3 else None, cases=[(x["market"], round(x["fill_p"], 6), x["out"], round(x["pnl"])) for x in ex])
    rules = []
    for k in (1, 2, 3):
        rules.append(cf("A +%d tick" % k, lambda o, k=k: next(((x[0], x[1]) for x in o["w"] if x[1] <= o["L"] + k * o["tick"]), None) if o["tick"] else None))
    for pcent in (0.1, 0.2, 0.3):
        rules.append(cf("A +%.1f %%" % pcent, lambda o, pc=pcent: next(((x[0], x[1]) for x in o["w"] if x[1] <= o["L"] * (1 + pc / 100)), None)))
    for T in (5, 10):
        for N in (1, 2, 3):
            def f(o, T=T, N=N):
                if not o["tick"]:
                    return None
                early = [x for x in o["w"] if x[0] <= o["t"] + T]
                if any(x[1] <= o["L"] for x in early):
                    return None
                last = early[-1][1] if early else o["L"]
                L2 = min(max(last, o["L"]), o["L"] + N * o["tick"])
                return next(((x[0], x[1]) for x in o["w"] if x[0] > o["t"] + T and x[1] <= L2), None)
            rules.append(cf("B re-quote at %d s, cap +%d tick" % (T, N), f))
    res["rules"] = rules
    # D: activity filter on the filled orders' real P&L
    D = []
    for K in (5, 10, 20, 40):
        rem_f = [o for o in filled if o["pre_n"] < K and o["pos_pnl"] is not None]; rem_e = [o for o in exp if o["pre_n"] < K]
        D.append(dict(K=K, removed_filled=len(rem_f), removed_expired=len(rem_e), lost_profit=round(sum(o["pos_pnl"] for o in rem_f if o["pos_pnl"] > 0)), avoided_loss=round(-sum(o["pos_pnl"] for o in rem_f if o["pos_pnl"] < 0)), net=round(-sum(o["pos_pnl"] for o in rem_f))))
    res["D"] = D
    res["filled_cases"] = [(o["market"], o["n"], o["n_below"], o["pre_n"]) for o in filled][:0]
    res["expired_cases"] = [dict(market=o["market"], t=dt.datetime.fromtimestamp(o["t"], KST).strftime("%m-%d %H:%M:%S"), L=o["L"], n=o["n"], minp=o["minp"], n_below=o["n_below"], pre=o["pre_n"], cls=classify(o)) for o in exp]
    return res


if __name__ == "__main__":
    import holdsim as HS
    O = EX.main(None)
    P = [p for p in HS.prep(EX.CS.load()) if p["strat"] == "MA" and p["tf"] == "30m"]
    wmean = st.mean(p["pnl"] for p in P if p["t_first_h"] is not None); size = st.mean(p["invested"] for p in P)
    res = dict(wmean=round(wmean), size=round(size), basis=run(O, SINCE, size, wmean), ref=run(O, None, size, wmean))
    json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1, default=str)
    for k in ("basis", "ref"):
        r = res[k]
        print(k, {x: r[x] for x in ("n", "filled", "expired", "classes", "escape", "model_fit", "compare")})
        for x in r["rules"]:
            print("  ", x["rule"], "extra", x["extra"], "slip%", x["slip_mean_pct"], "slip won", x["slip_won"], "first/stop/open", x["first"], x["stop"], x["open"], "net", x["net"], "h", x["h1"], x["h2"], "wo1", x["wo1"], "wo2", x["wo2"], "boot", x["boot"])
        print("   D", r["D"])
