package com.artitrade.mobile;

import java.util.ArrayList;
import java.util.List;

public final class StrategyPatternTest {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    private static final long DAY = 86400000L;
    private static final long BASE = java.time.LocalDate.of(2026, 12, 1).atStartOfDay(RealizedTrend.KST).toInstant().toEpochMilli();

    /** a trade bought at `hour` KST of day `d` and closed at 15:00 of day `d + 1`. */
    private static AnalysisV0990.Trade trade(int d, int hour, double pnl, String frame, double score) {
        AnalysisV0990.Trade t = new AnalysisV0990.Trade();
        t.key = "t" + d + "_" + hour + "_" + pnl + "_" + System.nanoTime();
        t.pnl = pnl;
        t.cost = 10000;
        t.entryAt = BASE + d * DAY + hour * 3600000L;
        t.exitAt = BASE + (d + 1) * DAY + 15 * 3600000L;
        t.frame = frame;
        t.buyScore = score;
        return t;
    }

    public static void main(String[] args) {
        // too short: nothing is claimed, the line says how many trades there are
        List<AnalysisV0990.Trade> few = new ArrayList<>();
        for (int i = 0; i < 5; i++) few.add(trade(i, 9, 100, "30m", -10));
        StrategyPattern.Line a = StrategyPattern.pattern(few), b = StrategyPattern.improvement(few);
        check(!a.found && a.text.equals("체결 5건 · 16건부터 표시"), a.text);
        check(!b.found && b.text.equals("체결 5건 · 24건부터 추천"), b.text);

        // two profit days (4 trades each, all won, bought 08~12) against 12 scattered trades bought 00~04 that mostly lose
        List<AnalysisV0990.Trade> t = new ArrayList<>();
        for (int d = 0; d < 2; d++) for (int i = 0; i < 4; i++) t.add(trade(d * 5, 9, 100, "30m", -30));
        for (int i = 0; i < 12; i++) t.add(trade(i * 3 + 20, 2, i < 2 ? 100 : -80, "30m", -30));
        StrategyPattern.Line p = StrategyPattern.pattern(t);
        check(p.found && p.text.startsWith("수익 몰린 날 공통: 08~12시 매수 ("), p.text);
        check(p.text.contains("100% vs 0%"), p.text);

        // no profit days: the bucket with the best win rate against the rest (frame 60m wins 8 of 8, 5m wins 1 of 10)
        List<AnalysisV0990.Trade> w = new ArrayList<>();
        for (int i = 0; i < 8; i++) w.add(trade(i * 4, 9, 100, "60m", 10));
        for (int i = 0; i < 10; i++) w.add(trade(i * 4 + 50, 9, i == 0 ? 10 : -60, "5m", 10));
        StrategyPattern.Line f = StrategyPattern.pattern(w);
        check(f.found && f.text.equals("60분봉 승률 100% (8/8건)"), f.text);

        // nothing stands out
        List<AnalysisV0990.Trade> flat = new ArrayList<>();
        for (int i = 0; i < 20; i++) flat.add(trade(i * 4, 9, i % 2 == 0 ? 100 : -100, "30m", 10));
        check(!StrategyPattern.pattern(flat).found, StrategyPattern.pattern(flat).text);

        // improvement: 14 trades of frame 5m lose in both halves (-70 each), 14 trades of 30m win; stopping 5m would have added 980 won
        List<AnalysisV0990.Trade> m = new ArrayList<>();
        for (int i = 0; i < 14; i++) m.add(trade(i * 2, 9, -70, "5m", 10));
        for (int i = 0; i < 14; i++) m.add(trade(i * 2 + 1, 9, 100, "30m", 10));
        StrategyPattern.Line imp = StrategyPattern.improvement(m);
        check(imp.found && imp.text.equals("5분봉 제외 시 +980원 (14건)"), imp.text);

        // evidence that is not in both halves is not recommended
        List<AnalysisV0990.Trade> late = new ArrayList<>();
        for (int i = 0; i < 14; i++) late.add(trade(i, 9, 100, "30m", 10));
        for (int i = 0; i < 14; i++) late.add(trade(i + 20, 9, i < 13 ? -40 : 50, "5m", 10));
        StrategyPattern.Line none = StrategyPattern.improvement(late);
        check(!none.text.contains("5분봉 제외"), none.text);
        System.out.println("StrategyPatternTest OK");
    }
}
