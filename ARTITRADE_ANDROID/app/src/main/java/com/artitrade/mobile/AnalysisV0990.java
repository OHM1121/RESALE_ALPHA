package com.artitrade.mobile;

import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 0.9.9 (#222): the integrated "analysis" tab. Light, from the SELL rows the app already holds (no new query, no network).
 *
 * One TRADE = all SELL rows of one position (position uid / id), its result = the sum of their net results and its percentage
 * = result / cost. The buy time is the position's entry time carried by the row (`entry_at`); a trade without it is counted in
 * the totals but not in the by-hour table, and the screen says how many. Every figure carries its n.
 * Suggestions are written only where the evidence is large enough (MIN_N trades in the bucket AND a clear gap); otherwise nothing is claimed.
 */
final class AnalysisV0990 {
    private AnalysisV0990() {}

    static final int MIN_N = 12;
    static final double GAP_PP = 12.0;          // win-rate gap (percentage points) against the rest that makes a bucket worth a remark
    static final double BIG_LOSS_PCT = -3.0;    // owner: losses of 3 % or more

    static final class Trade {
        String key;
        double pnl;
        double cost;
        long entryAt;       // epoch ms, 0 = unknown
        long exitAt;        // last SELL
        String frame = "";
        double pct() { return cost > 0 ? pnl / cost * 100.0 : Double.NaN; }
        boolean win() { return pnl > 0; }
    }

    static final class Bucket {
        final String label;
        int n, wins, bigLosses;
        double pctSum;
        int pctN;
        Bucket(String label) { this.label = label; }
        double winRate() { return n > 0 ? wins * 100.0 / n : Double.NaN; }
        double avgPct() { return pctN > 0 ? pctSum / pctN : Double.NaN; }
        void add(Trade t) {
            n++;
            if (t.win()) wins++;
            double p = t.pct();
            if (!Double.isNaN(p)) { pctSum += p; pctN++; if (p <= BIG_LOSS_PCT) bigLosses++; }
        }
    }

    static final class Result {
        int trades, withEntryTime, bigLosses;
        double winRate = Double.NaN, avgPct = Double.NaN, avgBigLossPct = Double.NaN;
        final Map<String, Bucket> byHour = new LinkedHashMap<>();   // 6 buckets of 4 h, KST
        final Map<String, Bucket> byFrame = new LinkedHashMap<>();
        final Map<String, Bucket> byWeekday = new LinkedHashMap<>();
        final List<String> remarks = new ArrayList<>();
        double avgHoldMinWin = Double.NaN, avgHoldMinLoss = Double.NaN;
    }

    private static final String[] HOURS = {"00~04시", "04~08시", "08~12시", "12~16시", "16~20시", "20~24시"};
    private static final String[] WEEKDAYS = {"월", "화", "수", "목", "금", "토", "일"};

    static List<Trade> trades(JSONArray executions) {
        Map<String, Trade> byPosition = new LinkedHashMap<>();
        if (executions != null) for (int i = 0; i < executions.length(); i++) {
            JSONObject r = executions.optJSONObject(i);
            if (r == null || !DailyProfitV0990.isSell(r)) continue;
            double pnl = DailyProfitV0990.pnl(r);
            if (Double.isNaN(pnl) || Double.isInfinite(pnl)) continue;
            String key = r.optString("position_uid", "").trim();
            if (key.isEmpty()) {
                long id = r.optLong("position_id", r.optLong("source_position_id", 0L));
                if (id > 0) key = "p" + id;
            }
            if (key.isEmpty()) {
                String code = r.optString("code", r.optString("symbol", ""));
                String entry = r.optString("entry_at", r.optString("entry_date", ""));
                key = (code.isEmpty() || entry.isEmpty()) ? "row" + i : "c" + code + "|" + entry;
            }
            Trade t = byPosition.computeIfAbsent(key, k -> new Trade());
            t.key = key;
            t.pnl += pnl;
            double cost = DashboardCountPolicyV0980.number(r, "buy_amount");
            if (!Double.isNaN(cost) && cost > 0) t.cost += cost;
            if (t.entryAt == 0 && r.has("entry_at") && !r.isNull("entry_at")) t.entryAt = RealizedTrend.time(r.opt("entry_at"));
            long at = DailyProfitV0990.rowTime(r);
            if (at > t.exitAt) t.exitAt = at;
            String frame = r.optString("tf", r.optString("frame", ""));
            if (!frame.isEmpty()) t.frame = frame;
        }
        return new ArrayList<>(byPosition.values());
    }

    static Result analyse(List<Trade> trades) {
        Result out = new Result();
        for (String h : HOURS) out.byHour.put(h, new Bucket(h));
        for (String w : WEEKDAYS) out.byWeekday.put(w, new Bucket(w));
        int wins = 0, pctN = 0, bigN = 0;
        double pctSum = 0, bigSum = 0, holdWin = 0, holdLoss = 0;
        int holdWinN = 0, holdLossN = 0;
        for (Trade t : trades) {
            out.trades++;
            if (t.win()) wins++;
            double p = t.pct();
            if (!Double.isNaN(p)) { pctSum += p; pctN++; if (p <= BIG_LOSS_PCT) { bigN++; bigSum += p; } }
            if (!t.frame.isEmpty()) out.byFrame.computeIfAbsent(t.frame, Bucket::new).add(t);
            if (t.entryAt > 0) {
                out.withEntryTime++;
                ZonedDateTime z = java.time.Instant.ofEpochMilli(t.entryAt).atZone(RealizedTrend.KST);
                out.byHour.get(HOURS[z.getHour() / 4]).add(t);
                out.byWeekday.get(WEEKDAYS[z.getDayOfWeek().getValue() - 1]).add(t);
                if (t.exitAt > t.entryAt) {
                    double min = (t.exitAt - t.entryAt) / 60000.0;
                    if (t.win()) { holdWin += min; holdWinN++; } else { holdLoss += min; holdLossN++; }
                }
            }
        }
        out.bigLosses = bigN;
        if (out.trades > 0) out.winRate = wins * 100.0 / out.trades;
        if (pctN > 0) out.avgPct = pctSum / pctN;
        if (bigN > 0) out.avgBigLossPct = bigSum / bigN;
        if (holdWinN > 0) out.avgHoldMinWin = holdWin / holdWinN;
        if (holdLossN > 0) out.avgHoldMinLoss = holdLoss / holdLossN;
        remarks(out, out.byHour, "시간대", true);
        remarks(out, out.byWeekday, "요일", true);
        remarks(out, out.byFrame, "시간봉", false);
        if (bigN >= 5 && out.trades > 0)
            out.remarks.add(String.format(Locale.KOREA, "손실 -3%% 이하 %d건(전체 %d건 중 %.0f%%), 평균 %.1f%%.", bigN, out.trades, bigN * 100.0 / out.trades, out.avgBigLossPct));
        return out;
    }

    /** A remark only when a bucket has MIN_N trades and its win rate differs from all OTHER trades by GAP_PP points. */
    private static void remarks(Result out, Map<String, Bucket> buckets, String what, boolean timeOfBuy) {
        int totalN = 0, totalWins = 0;
        for (Bucket b : buckets.values()) { totalN += b.n; totalWins += b.wins; }
        for (Bucket b : buckets.values()) {
            if (b.n < MIN_N || totalN - b.n < MIN_N) continue;
            double rest = (totalWins - b.wins) * 100.0 / (totalN - b.n);
            double gap = b.winRate() - rest;
            if (Math.abs(gap) < GAP_PP) continue;
            out.remarks.add(String.format(Locale.KOREA, "%s %s%s: 승률 %.0f%% (%d건) — 나머지 %.0f%%보다 %.0f%%p %s.",
                what, b.label, timeOfBuy ? " 매수" : "", b.winRate(), b.n, rest, Math.abs(gap), gap < 0 ? "낮음" : "높음"));
        }
    }
}
