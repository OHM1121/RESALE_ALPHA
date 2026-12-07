package com.artitrade.mobile;

import java.text.NumberFormat;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 1.4.5 (#273, owner 2026-12-07): the "패턴" card of a strategy dashboard is COMPUTED from the strategy's own fills, so it changes every time the
 * fill history grows (the dashboard is drawn again on every refresh from the same SELL rows the analysis tab uses; nothing is stored).
 *
 * Line 2, pattern: the days on which several trades of the strategy closed and most of them won (a "profit day": >= 3 trades closed that KST day and
 * >= 70 % won) are compared with all other days; the feature value (buy hour, weekday, time frame, market score at the buy, BTC relation) that is most
 * over-represented on the profit days is the pattern. With fewer than two profit days the feature value with the best win rate against the rest is
 * named instead. Line 3, improvement: the best change from AnalysisV0990.suggestions (stop buying in a bucket whose trades lost money in BOTH
 * chronological halves, or a -3 % stop), i.e. the filter with the largest net effect in won (loss avoided minus profit given up, rule R26).
 * Both lines say how many trades they rest on and say so plainly when the history is too short. Hindsight on the same data: a recommendation, not a proof.
 */
final class StrategyPattern {
    private StrategyPattern() { }

    static final int MIN_TRADES = 16;            // fewer closed trades: nothing is claimed
    static final int MIN_BUCKET = 6;             // trades a feature value needs before it can be named
    static final int CLUSTER_SIZE = 3;           // trades closed on one KST day to call it a profit-day candidate
    static final double CLUSTER_WIN = 70.0;      // % of them won
    static final double CLUSTER_GAP = 0.25;      // share on profit days minus share on the other days
    static final int MIN_FOR_SUGGESTION = AnalysisV0990.MIN_N * 2;

    private static final String[] KINDS = {"FRAME", "HOUR", "WEEKDAY", "SCORE", "BTC"};

    static final class Line {
        final boolean found;
        final String text;

        Line(boolean found, String text) {
            this.found = found;
            this.text = text;
        }
    }

    // ------------------------------------------------------------------ helpers
    private static String key(String kind, AnalysisV0990.Trade t) {
        switch (kind) {
            case "FRAME": return t.frame == null ? "" : t.frame;
            case "SCORE": return AnalysisV0990.scoreBand(t.buyScore);
            case "BTC": return t.btc == null ? "" : t.btc;
            case "HOUR": return t.entryAt > 0 ? AnalysisV0990.hourBucket(t.entryAt) : "";
            default: return t.entryAt > 0 ? AnalysisV0990.weekday(t.entryAt) : "";
        }
    }

    private static String frameLabel(String f) {
        if ("5m".equals(f)) return "5분봉";
        if ("30m".equals(f)) return "30분봉";
        if ("60m".equals(f)) return "60분봉";
        if ("day".equals(f)) return "일봉";
        return f;
    }

    /** "12~16시 매수", "수요일 매수", "30분봉", "매수 시점수 -20~-1", "BTC추종". */
    static String describe(String kind, String bucket) {
        switch (kind) {
            case "FRAME": return frameLabel(bucket);
            case "HOUR": return bucket + " 매수";
            case "WEEKDAY": return bucket + "요일 매수";
            case "SCORE": return "시점수 " + bucket;
            default: return bucket;
        }
    }

    private static long day(long ms) {
        return Instant.ofEpochMilli(ms).atZone(RealizedTrend.KST).toLocalDate().toEpochDay();
    }

    private static int pct(double share) {
        return (int) Math.round(share * 100.0);
    }

    // ------------------------------------------------------------------ pattern
    static Line pattern(List<AnalysisV0990.Trade> trades) {
        int n = trades == null ? 0 : trades.size();
        if (n < MIN_TRADES) return new Line(false, "체결 " + n + "건 · " + MIN_TRADES + "건부터 표시");
        Map<Long, List<AnalysisV0990.Trade>> byDay = new LinkedHashMap<>();
        for (AnalysisV0990.Trade t : trades) if (t.exitAt > 0) byDay.computeIfAbsent(day(t.exitAt), k -> new ArrayList<>()).add(t);
        List<AnalysisV0990.Trade> profitDayTrades = new ArrayList<>();
        List<AnalysisV0990.Trade> otherTrades = new ArrayList<>();
        int profitDays = 0;
        for (List<AnalysisV0990.Trade> d : byDay.values()) {
            int wins = 0;
            for (AnalysisV0990.Trade t : d) if (t.win()) wins++;
            if (d.size() >= CLUSTER_SIZE && wins * 100.0 / d.size() >= CLUSTER_WIN) {
                profitDays++;
                profitDayTrades.addAll(d);
            } else {
                otherTrades.addAll(d);
            }
        }
        if (profitDays >= 2 && profitDayTrades.size() >= MIN_BUCKET && otherTrades.size() >= MIN_BUCKET) {
            String bestKind = null, bestBucket = null;
            double bestDiff = CLUSTER_GAP, bestP = 0, bestQ = 0;
            for (String kind : KINDS) {
                Map<String, Integer> p = new HashMap<>(), q = new HashMap<>();
                for (AnalysisV0990.Trade t : profitDayTrades) {
                    String k = key(kind, t);
                    if (!k.isEmpty()) p.merge(k, 1, Integer::sum);
                }
                for (AnalysisV0990.Trade t : otherTrades) {
                    String k = key(kind, t);
                    if (!k.isEmpty()) q.merge(k, 1, Integer::sum);
                }
                for (Map.Entry<String, Integer> e : p.entrySet()) {
                    if (e.getValue() < 3) continue;
                    double sp = e.getValue() / (double) profitDayTrades.size();
                    double sq = q.getOrDefault(e.getKey(), 0) / (double) otherTrades.size();
                    if (sp - sq > bestDiff) {
                        bestDiff = sp - sq;
                        bestKind = kind;
                        bestBucket = e.getKey();
                        bestP = sp;
                        bestQ = sq;
                    }
                }
            }
            if (bestKind != null)
                return new Line(true, "수익 몰린 날 공통: " + describe(bestKind, bestBucket) + " (" + pct(bestP) + "% vs " + pct(bestQ) + "%)");
        }
        // fewer than two profit days (or nothing stands out on them): the feature value with the best win rate against the rest
        int totalWins = 0;
        for (AnalysisV0990.Trade t : trades) if (t.win()) totalWins++;
        String bestKind = null, bestBucket = null;
        double bestGap = AnalysisV0990.GAP_PP, bestRate = 0;
        int bestWins = 0, bestN = 0;
        for (String kind : KINDS) {
            Map<String, List<AnalysisV0990.Trade>> groups = new LinkedHashMap<>();
            for (AnalysisV0990.Trade t : trades) {
                String k = key(kind, t);
                if (!k.isEmpty()) groups.computeIfAbsent(k, x -> new ArrayList<>()).add(t);
            }
            for (Map.Entry<String, List<AnalysisV0990.Trade>> e : groups.entrySet()) {
                List<AnalysisV0990.Trade> g = e.getValue();
                if (g.size() < MIN_BUCKET || g.size() >= n) continue;
                int wins = 0;
                double sum = 0;
                for (AnalysisV0990.Trade t : g) {
                    if (t.win()) wins++;
                    sum += t.pnl;
                }
                if (sum <= 0) continue;
                double rate = wins * 100.0 / g.size();
                double rest = (totalWins - wins) * 100.0 / (n - g.size());
                if (rate - rest > bestGap) {
                    bestGap = rate - rest;
                    bestKind = kind;
                    bestBucket = e.getKey();
                    bestRate = rate;
                    bestWins = wins;
                    bestN = g.size();
                }
            }
        }
        if (bestKind != null)
            return new Line(true, describe(bestKind, bestBucket) + " 승률 " + Math.round(bestRate) + "% (" + bestWins + "/" + bestN + "건)");
        return new Line(false, "뚜렷한 공통점 없음 (" + n + "건 검토)");
    }

    // ------------------------------------------------------------------ improvement
    static Line improvement(List<AnalysisV0990.Trade> trades) {
        int n = trades == null ? 0 : trades.size();
        if (n < MIN_FOR_SUGGESTION) return new Line(false, "체결 " + n + "건 · " + MIN_FOR_SUGGESTION + "건부터 추천");
        AnalysisV0990.Suggestion best = null;
        for (AnalysisV0990.Suggestion s : AnalysisV0990.suggestions(trades)) {            // sorted: consistent ones / the stop first, by gain
            if (s.consistent || "STOP".equals(s.kind)) {
                best = s;
                break;
            }
        }
        if (best == null) return new Line(false, "추천할 조건 없음 (" + n + "건 검토)");
        String won = NumberFormat.getIntegerInstance(Locale.KOREA).format(best.gain);
        if ("STOP".equals(best.kind))
            return new Line(true, best.bucket + " 손절 시 최대 +" + won + "원 (" + best.n + "건)");
        return new Line(true, describe(best.kind, best.bucket) + " 제외 시 +" + won + "원 (" + best.n + "건)");
    }
}
