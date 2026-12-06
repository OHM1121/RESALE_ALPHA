"""2026-12-06 (owner: 'if I hold 4 coins A B C D, A B C each +1.5 % and D alone -6 %, ignore the normal exit conditions and net D against the winners; the trigger fires only when D is at -6 % or worse; run the backtest again with this rule').
Coin MA 30m and coin MarketTrend 30m of capbt30.py (same candles, same app rules, same top-50 gate, same costs, window 2024-12-06 .. 2026-12-01), now simulated on the ACCOUNT bar by bar because the rule needs the state of every open position:
  account: 5,000,000 won, 1/5 of the account at the month start per entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn at the month end (month = month of the exit) - the account of capbt30acct.py, reproduced first with the rule switched off;
  netting rule: at the CLOSE of every 30m bar, if some open position is at -X % or worse (X = 6; total result of the position on its original size: realised parts + the remaining part at the bar close) AND at least one other open position is in profit (> 0 %), every position at -X % or worse AND every position in profit is closed at that bar close (the normal exits - stop, targets, trail, time - are ignored for them); positions between 0 % and -X % stay.
R26 reading: for every netted position the result with the netting is compared with the result it would have had left alone (its own natural exit, same size): profit given up (winners closed early), loss avoided (losers closed at -X % instead of their natural result); the effect is positive only if the loss avoided is larger than the profit given up. Second-order effects (the freed slots take other entries, coins blocked in the old run) are inside the account totals, not in this split.
Env ARTITRADE_ANALYSIS_WORK = ana3y. Usage: python3 -I capnet.py [build]"""
import os, sys, json, glob, pickle, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capbt30 as B
import edgetest as E

W = B.W; STEP = 1800
SEED = 5000000


def trade_path(kind, o, h, l, c, i, cost, lb_stop):
    """capbt30.trade with the marked result at every bar close while the position is open: (net %, exit bar, hit, path) path[j] = % of the original size if the whole position were sold at the close of bar first + j."""
    n = len(c); first = i + 1
    if first >= n - 2:
        return None
    e = c[i] if kind == "MA" else o[first]
    trail = 0.03 if kind == "MA" else 0.04; hold = 160 if kind == "MA" else 200
    t1 = e * (1 + B.T1); t2 = t1 * (1 + B.T2X); stage = 0; pnl = 0.0; qty = 1.0; peak = e; hit = False; path = []
    ignore_lb = lb_stop is None or lb_stop >= e
    for k in range(first, min(n, first + hold + 1)):
        if k >= first + hold:
            pnl += qty * (o[k] / e - 1); return 100 * pnl - cost, k, hit, path
        if l[k] <= 0.85 * e:
            pnl += qty * (min(0.85 * e, o[k]) / e - 1); return 100 * pnl - cost, k, hit, path
        if stage == 1 and l[k] <= 1.01 * e:
            pnl += qty * (min(1.01 * e, o[k]) / e - 1); return 100 * pnl - cost, k, hit, path
        if stage == 2:
            peak = max(peak, h[k]); lev = max(peak * (1 - trail), t1)
            if l[k] <= lev:
                pnl += qty * (min(lev, o[k]) / e - 1); return 100 * pnl - cost, k, hit, path
        if stage == 0 and h[k] >= t1:
            pnl += B.F1 * (t1 / e - 1); qty -= B.F1; stage = 1; hit = True
        if stage == 1 and h[k] >= t2:
            pnl += B.F2 * (t2 / e - 1); qty -= B.F2; stage = 2; peak = max(peak, h[k])
        if not ignore_lb and c[k] < lb_stop:
            pnl += qty * (c[k] / e - 1); return 100 * pnl - cost, k, hit, path
        path.append(100 * (pnl + qty * (c[k] / e - 1)))
    k = min(n - 1, first + hold)
    pnl += qty * (c[k] / e - 1); return 100 * pnl - cost, k, hit, path


def build():
    rk = B.load_ranks(); res = {"MA": [], "MT": []}
    for f in sorted(glob.glob(os.path.join(W, "c30", "KRW-*.json"))):
        rows = json.load(open(f))
        if len(rows) <= 400:
            continue
        m = os.path.basename(f)[:-5]; t, o, h, l, c = B.arrays(rows); cost = E.coin_cost(m, -1.0)
        evs = {"MA": B.ma_events(c), "MT": B.mt_events(c)}
        for kind in ("MA", "MT"):
            free = -1
            for i in evs[kind]:
                tt = int(t[i])
                if not (B.START <= tt < B.END) or i <= free:
                    continue
                try:
                    r_ = rk.at[tt // 86400 - 1, m]
                except KeyError:
                    continue
                if not (r_ <= 50):
                    continue
                lb = float(np.min(l[i - 49:i + 1])) if kind == "MA" else (float(np.mean(l[i - 199:i + 1])) if i >= 199 else None)
                out = trade_path(kind, o, h, l, c, i, cost, lb)
                if out is None:
                    continue
                r, kx, hit, path = out
                free = kx
                res[kind].append(dict(m=m, kind=kind, t0=int(t[i + 1] if kind == "MT" else t[i]), t1=int(t[kx]), r=r, cost=cost, first_ts=int(t[i + 1]), path=path))
    pickle.dump(res, open(os.path.join(W, "capnet_trades.pkl"), "wb"))
    return res


def month_end(y, m):
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return int(dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc).timestamp())


def ymk(t):
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc); return (d.year, d.month)


def simulate(trades, net_x=None, first=(2024, 12), last=(2026, 11), slots=5, per_day=2, frac=0.2, keep=0.70):
    """net_x None = the plain account (capbt30acct); net_x = 6.0 -> the netting rule at -6 %."""
    trades = sorted(trades, key=lambda x: x["t0"])                   # stable: the original order inside one bar
    cash = float(SEED); invested = 0.0; base = float(SEED); pool = 0.0
    openp = []; perday = collections.Counter(); taken = []; month_pnl = collections.defaultdict(float); log = collections.OrderedDict()
    cur = first; ei = 0; netted = []
    t_first = trades[0]["t0"] if trades else 0
    s = (t_first // STEP) * STEP; s_end = B.END + 40 * 86400

    def book(p, r, s_exit, kind):
        nonlocal cash, invested
        pnl = p["size"] * r / 100.0
        cash += p["size"] + pnl; invested -= p["size"]; month_pnl[ymk(s_exit)] += pnl
        p["pnl"] = pnl; p["exit_kind"] = kind; p["exit_ts"] = s_exit

    def close_month(key, upto):
        nonlocal cash, pool, base, openp
        keepl = []
        for p in sorted(openp, key=lambda p: p["t1"]):
            if p["t1"] <= upto: book(p, p["r"], p["t1"], "NATURAL")
            else: keepl.append(p)
        openp = keepl
        P = month_pnl[key]; out = 0.0
        if P > 0:
            out = (1 - keep) * P; cash -= out; pool += out
        base = cash + invested
        log[key] = (P, out, base, pool)

    while s <= s_end and (ei < len(trades) or openp):
        # natural exits of this bar (the plain account's settle(t0))
        keepl = []
        for p in sorted(openp, key=lambda p: p["t1"]):
            if p["t1"] <= s: book(p, p["r"], p["t1"], "NATURAL")
            else: keepl.append(p)
        openp = keepl
        while month_end(*cur) <= s and cur <= last:
            close_month(cur, month_end(*cur) - 1); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)
        while ei < len(trades) and trades[ei]["t0"] <= s:
            x = trades[ei]; ei += 1
            if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day:
                continue
            size = min(frac * base, cash)
            if size <= 0:
                continue
            cash -= size; invested += size; perday[x["t0"] // 86400] += 1
            p = dict(x, size=size); openp.append(p); taken.append(p)
        if net_x is not None and len(openp) >= 2:
            marks = []
            for p in openp:
                j = (s - p["first_ts"]) // STEP
                marks.append(p["path"][j] if 0 <= j < len(p["path"]) else None)
            los = [p for p, mk in zip(openp, marks) if mk is not None and mk <= -net_x]
            win = [p for p, mk in zip(openp, marks) if mk is not None and mk > 0]
            if los and win:
                keepl = []
                for p, mk in zip(openp, marks):
                    if p in los or p in win:
                        r = mk - p["cost"]
                        p["net_mark"] = mk; p["net_r"] = r; p["role"] = "LOSER" if p in los else "WINNER"
                        book(p, r, s + STEP, "NET")
                        netted.append(p)
                    else:
                        keepl.append(p)
                openp = keepl
        s += STEP
    while cur <= last:
        close_month(cur, month_end(*cur) - 1); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)
    for p in openp:
        book(p, p["r"], p["t1"], "NATURAL")
    return taken, log, cash + pool, pool, netted


def summary(name, taken, log, total, pool, extra=""):
    neg = sum(1 for v in log.values() if v[0] < 0); pos = sum(1 for v in log.values() if v[0] > 0)
    peak = SEED; mdd = 0.0
    for k, v in log.items():
        w = v[2] + v[3]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    wins = sum(1 for p in taken if p.get("pnl", 0) > 0)
    print("%s: 진입 %d건(이긴 %d건), 최종 총액 %s원 (순수익 %s원, %+.1f%%), 이익 난 달 %d / 손실 난 달 %d (24개월), 월말 총자산 최대 하락 %.1f%%%s" % (name, len(taken), wins, format(round(total), ","), format(round(total - SEED), "+,"), 100 * (total / SEED - 1), pos, neg, 100 * mdd, extra))
    return dict(total=total, neg=neg, pos=pos, mdd=mdd, n=len(taken))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "build" or not os.path.exists(os.path.join(W, "capnet_trades.pkl")):
        res = build()
    else:
        res = pickle.load(open(os.path.join(W, "capnet_trades.pkl"), "rb"))
    sets = {"MA 30분": res["MA"], "마켓트렌드 30분": res["MT"], "MA + 마켓트렌드": res["MA"] + res["MT"]}
    ref = {"MA 30분": 674840, "마켓트렌드 30분": 1913010, "MA + 마켓트렌드": 456410}
    f = lambda v: format(round(v), "+,") + "원"
    out = {}
    for name, tr in sets.items():
        print("\n### " + name)
        tk0, lg0, tot0, pool0, _ = simulate(tr, None)
        print("(재현 확인) 규칙 없음: 최종 %s원 — capbt30acct 결과 %s원 (차이 %s원)" % (format(round(tot0), ","), format(ref[name], ","), format(round(tot0 - ref[name]), "+,")))
        s0 = summary("규칙 없음", tk0, lg0, tot0, pool0)
        for x in (6.0, 4.0, 8.0):
            tk, lg, tot, pool, nt = simulate(tr, x)
            los = [p for p in nt if p["role"] == "LOSER"]; win = [p for p in nt if p["role"] == "WINNER"]
            # R26 split on the netted positions: result with the netting minus result left alone (same size)
            give = sum(min(0.0, p["pnl"] - p["size"] * p["r"] / 100.0) for p in nt); avoid = sum(max(0.0, p["pnl"] - p["size"] * p["r"] / 100.0) for p in nt)
            wgive = sum(p["pnl"] - p["size"] * p["r"] / 100.0 for p in win); lgain = sum(p["pnl"] - p["size"] * p["r"] / 100.0 for p in los)
            events = len({p["exit_ts"] for p in nt})
            s1 = summary("상계 규칙 (손실 %.0f%% 이상 종목이 있고 이익 종목이 있으면)" % x, tk, lg, tot, pool, ", 발동 %d번(%d종목 청산)" % (events, len(nt)))
            print("   기준 대비 최종 총액 변화 %s원 / 손실 난 달 %d -> %d개월 / 월말 최대 하락 %.1f%% -> %.1f%%" % (format(round(tot - tot0), "+,"), s0["neg"], s1["neg"], 100 * s0["mdd"], 100 * s1["mdd"]))
            print("   R26 (상계된 종목만, 그대로 뒀을 때와 비교): 이긴 종목 쪽 변화 %s원, 진 종목 쪽 변화 %s원 -> 합계 %s원 (%s)" % (format(round(wgive), "+,"), format(round(lgain), "+,"), format(round(wgive + lgain), "+,"), "상계가 이득" if wgive + lgain > 0 else "상계가 손해"))
            if x == 6.0:
                out[name] = (lg0, lg)
        a, b = out[name]
        print("\n| 월 | 규칙 없음 월 순수익 | 상계(6%) 월 순수익 |\n|---|---|---|")
        for k in a:
            print("| %d년 %d월 | %s | %s |" % (k[0], k[1], f(a[k][0]), f(b[k][0] if k in b else 0)))


if __name__ == "__main__":
    main()
