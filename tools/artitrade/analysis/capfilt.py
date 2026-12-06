"""2026-12-06 (owner 'yes'): two filters from the surge study (§38) added to candidate 1 (short), same account as capc1full.py (5,000,000 won, 1/4 per position, <= 4 positions, <= 2 entries a day, compounding, no withdrawal, Upbit KRW BTC line, 2024-01..2026-11): (F) skip the signal when the funding paid on the signal day is >= 0.05 % (longs crowded: surges continued +8.8 %); (P) skip when the coin rose >= 20 % in the 30 days before the signal day (continuation: +7.0 %). Thresholds were read from the same data (in-sample) and are not tuned; stability by year is printed. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, bisect, random, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capshort2 as S
import capcompound as C
import capwithdraw as WD
import capfinal as F

SEED = F.SEED


def features():
    perp = S.load_perp(); feat = {}
    for coin, (D, ft, fr) in perp.items():
        D = D.reset_index(drop=True); d = D["d"].values; c = D["c"].values
        for i in range(31, len(D)):
            if d[i] - d[i - 1] != 1 or d[i - 30] != d[i] - 30:
                continue
            fi = bisect.bisect_right(ft, d[i] * 86400); fj = bisect.bisect_right(ft, (d[i] + 1) * 86400)
            feat[(coin, int(d[i]))] = (100 * sum(fr[fi:fj]), 100 * (c[i - 1] / c[i - 31] - 1))
    return feat


def simulate(tr):
    return WD.simulate(tr, keep=1.0, frac=0.25, slots=4, first=(2024, 1), last=(2026, 11))


def main():
    C.START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    tr = sorted([x for x in C.raw("U") if x["side"] == "숏"], key=lambda x: x["t0"])
    feat = features()
    for x in tr:
        fe = feat.get((x["m"], x["t0"] // 86400 - 1))
        x["fund"], x["prior"] = fe if fe else (float("nan"), float("nan"))
    variants = [("필터 없음", lambda x: True), ("펀딩 0.05% 이상 제외", lambda x: not (x["fund"] >= 0.05)), ("직전 30일 +20% 이상 상승 제외", lambda x: not (x["prior"] >= 20)),
                ("둘 다 제외", lambda x: not (x["fund"] >= 0.05) and not (x["prior"] >= 20))]
    print("| 변형 | 신호 | 진입 | 최종 자산 | 수익률 | 2024 | 2025 | 2026 | 두 11월 몫 | 손실 난 달 | 최대 하락 | 제외된 거래 평균 | 남은 거래 평균 |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, keep in variants:
        kept = [x for x in tr if keep(x)]; dropped = [x for x in tr if not keep(x)]
        taken, log, total, pool, acct, ent, cl = simulate(kept)
        yp = collections.defaultdict(float)
        for (y, m), v in log.items():
            yp[y] += v[0]
        allp = sum(v[0] for v in log.values()); nov = sum(v[0] for (y, m), v in log.items() if m == 11 and y >= 2025)
        peak = SEED; mdd = 0.0
        for k, (P, a, o, b, p) in log.items():
            peak = max(peak, b); mdd = max(mdd, (peak - b) / peak)
        neg = sum(1 for v in log.values() if v[0] < 0)
        print("| %s | %d건 | %d건 | %s원 | %+.1f%% | %s | %s | %s | %s | %d개월 | %.1f%% | %s | %+.2f%% |" % (name, len(kept), len(taken), format(round(total), ","), 100 * (total / SEED - 1), format(round(yp[2024]), "+,"), format(round(yp[2025]), "+,"), format(round(yp[2026]), "+,"),
              "%.0f%%" % (100 * nov / allp) if allp > 0 else "-", neg, 100 * mdd, ("%+.2f%% (%d건)" % (statistics.mean(x["r"] for x in dropped), len(dropped))) if dropped else "-", statistics.mean(x["r"] for x in kept)))
    # by year: mean per signal of dropped vs kept, both filters
    print("\n연도별 신호 평균 수익 (둘 다 제외 기준: 제외된 신호 / 남은 신호):")
    for y in (2024, 2025, 2026):
        a = [x for x in tr if dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).year == y]
        dr = [x for x in a if (x["fund"] >= 0.05) or (x["prior"] >= 20)]; kp = [x for x in a if not ((x["fund"] >= 0.05) or (x["prior"] >= 20))]
        print("  %d년: 제외 %s / 남음 %s" % (y, ("%+.2f%% (%d건)" % (statistics.mean(x["r"] for x in dr), len(dr))) if dr else "0건", ("%+.2f%% (%d건)" % (statistics.mean(x["r"] for x in kp), len(kp))) if kp else "0건"))
    kept = [x for x in tr if not (x["fund"] >= 0.05) and not (x["prior"] >= 20)]
    taken, log, total, pool, acct, ent, cl = simulate(kept)
    print("\n(둘 다 제외) 월별:")
    print("| 월 | 숏 진입 | 청산 | 그 달 순수익(청산 기준) | 월말 시드 |\n|---|---|---|---|---|")
    f = lambda v: format(round(v), "+,") + "원"
    for key, (P, a, o, b, p) in log.items():
        if ent[key][1] or cl[key]:
            print("| %d년 %d월 | %d건 | %d건 | %s | %s원 |" % (key[0], key[1], ent[key][1], cl[key], f(P), format(round(b), ",")))
    finals = []; rnd = random.Random(5)
    for _ in range(300):
        t2 = list(kept); rnd.shuffle(t2); t2.sort(key=lambda x: x["t0"]); finals.append(simulate(t2)[2])
    finals.sort()
    print("무작위 순서 300번 최종 자산: 중앙값 %s원, 5%% %s원, 95%% %s원" % (format(round(statistics.median(finals)), ","), format(round(finals[15]), ","), format(round(finals[285]), ",")))


if __name__ == "__main__":
    main()
