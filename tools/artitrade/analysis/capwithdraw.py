"""2026-12-06 (owner: 'with the condition of the 5,032,043 won run, at every month end only 50 % of the month's profit is added to the next month's seed (compounding), the rest is set aside').
Same account as capcompound.py (candidates 1 + 4, Upbit KRW BTC line, 2 positions at once, each entry = 1/2 of the account equity at the START of the month, <= 2 entries a day; profit booked at the exit day). At every month end: month profit P (realised that month); if P > 0, 50 % of P is taken out of the account (set aside), if P < 0 the loss stays in the account. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, random, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capcompound as C

SEED = C.SEED


def ym(t):
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc); return (d.year, d.month)


def month_end(y, m):
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return int(dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc).timestamp())


def simulate(trades, keep=0.5, frac=0.5, slots=2, per_day=2, first=(2025, 1), last=(2026, 11)):
    cash = float(SEED); invested = 0.0; openp = []; perday = collections.Counter(); taken = []
    pool = 0.0; month_pnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first; base = float(SEED); ent = collections.defaultdict(lambda: [0, 0]); cl = collections.Counter()

    def settle(upto):
        nonlocal cash, invested, openp
        keepl = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                cash += o["size"] + o["pnl"]; invested -= o["size"]; month_pnl[ym(o["t1"])] += o["pnl"]; cl[ym(o["t1"])] += 1
            else:
                keepl.append(o)
        openp = keepl

    def close_month(key):
        nonlocal cash, pool, base
        settle(month_end(*key) - 1)
        P = month_pnl[key]; out = 0.0
        if P > 0:
            out = (1 - keep) * P; cash -= out; pool += out
        base = cash + invested
        log[key] = (P, P - out if P > 0 else P, out, base, pool)

    def advance_to(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur)
            y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)

    for x in trades:
        advance_to(x["t0"]); settle(x["t0"])
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day:
            continue
        size = min(frac * base, cash)
        if size <= 0:
            continue
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o); ent[ym(x["t0"])][0 if x["side"] == "롱" else 1] += 1
    advance_to(month_end(*last) + 1)
    settle(10 ** 12)
    total = cash + pool
    return taken, log, total, pool, cash, ent, cl


def main():
    tr = sorted(C.raw("U"), key=lambda x: x["t0"])
    taken, log, total, pool, acct, ent, cl = simulate(tr)
    print("| 월 | 롱 진입 | 숏 진입 | 청산 | 그 달 손익(청산 기준) | 시드에 넣음 | 따로 뺌 | 다음 달 시드 | 따로 둔 돈 누계 |\n|---|---|---|---|---|---|---|---|---|")
    f = lambda v: format(round(v), "+,") + "원"
    for key, (P, added, out, base, p) in log.items():
        print("| %d년 %d월 | %d건 | %d건 | %d건 | %s | %s | %s | %s원 | %s원 |" % (key[0], key[1], ent[key][0], ent[key][1], cl[key], f(P), f(added), f(-out) if out else "0원", format(round(base), ","), format(round(p), ",")))
    neg = sum(1 for v in log.values() if v[0] < 0)
    print("최종: 계좌 %s원 + 따로 둔 돈 %s원 = 총 %s원 (수익률 %+.1f%%), 진입 %d건, 손실 난 달 %d개월" % (format(round(acct), ","), format(round(pool), ","), format(round(total), ","), 100 * (total / SEED - 1), len(taken), neg))
    peak = SEED; mdd = 0.0
    for key, (P, added, out, base, p) in log.items():
        w = base + p; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    print("총자산(계좌+따로 둔 돈) 월말 기준 최대 하락 %.1f%%" % (100 * mdd))
    for keep, lab in ((1.0, "전액 복리(월 단위 재계산)"), (0.5, "수익의 50%만 복리"), (0.0, "수익 전부 따로 둠(원금 2,000,000원 고정)")):
        r = simulate(tr, keep=keep)
        print("비교 · %s: 총 %s원 (계좌 %s원 + 따로 둔 돈 %s원)" % (lab, format(round(r[2]), ","), format(round(r[4]), ","), format(round(r[3]), ",")))
    finals = []; rnd = random.Random(5)
    for _ in range(300):
        t2 = list(tr); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"]); finals.append(simulate(t2)[2])
    finals.sort()
    print("무작위 순서 300번의 총 자산: 중앙값 %s원, 5%% %s원, 95%% %s원" % (format(round(statistics.median(finals)), ","), format(round(finals[15]), ","), format(round(finals[285]), ",")))


if __name__ == "__main__":
    main()
