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
        double buyScore = Double.NaN;     // 1.0.4: market score at the BUY (journal join in the ledger layer), NaN = not recorded
        double sellScore = Double.NaN;    // market score at the LAST sell
        String btc = "";                  // coin: BTC follow verdict word ("BTC추종" / "BTC무관" / "BTC반대"), "" = not recorded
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
        final Map<String, Bucket> byBuyScore = new LinkedHashMap<>();   // 1.0.4: by the market score AT THE BUY
        final Map<String, Bucket> byBtc = new LinkedHashMap<>();
        int withBuyScore, withSellScore;
        double avgSellScoreMinusBuy = Double.NaN;
        final List<String> remarks = new ArrayList<>();
        double avgHoldMinWin = Double.NaN, avgHoldMinLoss = Double.NaN;
    }

    private static final String[] HOURS = {"00~04시", "04~08시", "08~12시", "12~16시", "16~20시", "20~24시"};
    private static final String[] WEEKDAYS = {"월", "화", "수", "목", "금", "토", "일"};
    static final String[] SCORE_BANDS = {"-100~-81", "-80~-61", "-60~-41", "-40~-21", "-20~-1", "0~19", "20~39", "40~59", "60~79", "80~100"};

    /** Same 20-point bands as the ledger (`market_research_v033.market_band`); "" when the score is missing or outside [-100, 100]. */
    static String scoreBand(double score) {
        if (Double.isNaN(score) || Double.isInfinite(score) || score < -100 || score > 100) return "";
        return SCORE_BANDS[Math.min(SCORE_BANDS.length - 1, (int) Math.floor((score + 100) / 20))];
    }

    /** The BTC word of a coin row label such as "BTC무관 9/9" (display text written by the ledger layer); "" when none. */
    static String btcWord(String label) {
        if (label == null) return "";
        String t = label.trim();
        for (String w : new String[]{"BTC추종", "BTC무관", "BTC반대"}) if (t.startsWith(w)) return w;
        return "";
    }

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
            if (Double.isNaN(t.buyScore) && r.has("buy_score") && !r.isNull("buy_score")) t.buyScore = r.optDouble("buy_score", Double.NaN);
            if (r.has("sell_score") && !r.isNull("sell_score") && at >= t.exitAt) t.sellScore = r.optDouble("sell_score", Double.NaN);
            if (t.btc.isEmpty()) t.btc = btcWord(r.optString("btc_follow", ""));
        }
        return new ArrayList<>(byPosition.values());
    }

    static Result analyse(List<Trade> trades) {
        Result out = new Result();
        for (String h : HOURS) out.byHour.put(h, new Bucket(h));
        for (String w : WEEKDAYS) out.byWeekday.put(w, new Bucket(w));
        for (String b : SCORE_BANDS) out.byBuyScore.put(b, new Bucket(b));
        for (String b : new String[]{"BTC추종", "BTC무관", "BTC반대"}) out.byBtc.put(b, new Bucket(b));
        double driftSum = 0; int driftN = 0;
        int wins = 0, pctN = 0, bigN = 0;
        double pctSum = 0, bigSum = 0, holdWin = 0, holdLoss = 0;
        int holdWinN = 0, holdLossN = 0;
        for (Trade t : trades) {
            out.trades++;
            if (t.win()) wins++;
            double p = t.pct();
            if (!Double.isNaN(p)) { pctSum += p; pctN++; if (p <= BIG_LOSS_PCT) { bigN++; bigSum += p; } }
            if (!t.frame.isEmpty()) out.byFrame.computeIfAbsent(t.frame, Bucket::new).add(t);
            String band = scoreBand(t.buyScore);
            if (!band.isEmpty()) { out.withBuyScore++; out.byBuyScore.get(band).add(t); }
            if (!Double.isNaN(t.sellScore)) out.withSellScore++;
            if (!Double.isNaN(t.buyScore) && !Double.isNaN(t.sellScore)) { driftSum += t.sellScore - t.buyScore; driftN++; }
            if (!t.btc.isEmpty()) out.byBtc.get(t.btc).add(t);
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
        if (driftN > 0) out.avgSellScoreMinusBuy = driftSum / driftN;
        if (holdWinN > 0) out.avgHoldMinWin = holdWin / holdWinN;
        if (holdLossN > 0) out.avgHoldMinLoss = holdLoss / holdLossN;
        return out;
    }

    // ------------------------------------------------------------------------------------------------ what to change
    /** One concrete change and what the SAME past trades would have earned with it (hindsight: the rule is found in the same data). */
    static final class Suggestion {
        String kind;          // FRAME | HOUR | WEEKDAY | SCORE | BTC | STOP
        String bucket;        // e.g. "30m", "00~04시"
        int n;                // trades affected
        long pnlOfThose;      // their summed result (KRW)
        long gain;            // result improvement if the change had been in place (KRW)
        boolean consistent;   // the bucket lost money in BOTH chronological halves
        double winRate;
    }

    static final double STOP_PCT = 3.0;

    private static String hourBucket(long entryAt) {
        return HOURS[java.time.Instant.ofEpochMilli(entryAt).atZone(RealizedTrend.KST).getHour() / 4];
    }

    private static String weekday(long entryAt) {
        return WEEKDAYS[java.time.Instant.ofEpochMilli(entryAt).atZone(RealizedTrend.KST).getDayOfWeek().getValue() - 1];
    }

    /**
     * Changes that would have raised the result, best first (at most 4):
     *  - stop buying in a frame / hour / weekday whose trades (>= MIN_N) lost money, if the loss repeats in both halves of the history;
     *  - a -3 % stop (upper bound: a trade that dipped below -3 % and then won cannot be seen in the fill rows).
     * Nothing is returned when the evidence is not that large.
     */
    static List<Suggestion> suggestions(List<Trade> trades) {
        List<Suggestion> out = new ArrayList<>();
        if (trades == null || trades.size() < MIN_N * 2) return out;
        long[] exits = new long[trades.size()];
        for (int i = 0; i < exits.length; i++) exits[i] = trades.get(i).exitAt;
        java.util.Arrays.sort(exits);
        long median = exits[exits.length / 2];
        long totalN = trades.size();
        for (String kind : new String[]{"FRAME", "HOUR", "WEEKDAY", "SCORE", "BTC"}) {
            Map<String, List<Trade>> groups = new LinkedHashMap<>();
            for (Trade t : trades) {
                String key = "FRAME".equals(kind) ? t.frame
                    : "SCORE".equals(kind) ? scoreBand(t.buyScore)
                    : "BTC".equals(kind) ? t.btc
                    : t.entryAt > 0 ? ("HOUR".equals(kind) ? hourBucket(t.entryAt) : weekday(t.entryAt)) : "";
                if (!key.isEmpty()) groups.computeIfAbsent(key, k -> new ArrayList<>()).add(t);
            }
            for (Map.Entry<String, List<Trade>> e : groups.entrySet()) {
                List<Trade> g = e.getValue();
                if (g.size() < MIN_N || g.size() >= totalN) continue;       // too few, or it IS the whole strategy
                long sum = 0, firstHalf = 0, secondHalf = 0;
                int wins = 0, a = 0, b = 0;
                for (Trade t : g) {
                    sum += Math.round(t.pnl);
                    if (t.win()) wins++;
                    if (t.exitAt <= median) { firstHalf += Math.round(t.pnl); a++; } else { secondHalf += Math.round(t.pnl); b++; }
                }
                if (sum >= 0) continue;
                Suggestion s = new Suggestion();
                s.kind = kind; s.bucket = e.getKey(); s.n = g.size(); s.pnlOfThose = sum; s.gain = -sum;
                s.winRate = wins * 100.0 / g.size();
                s.consistent = a >= 3 && b >= 3 && firstHalf < 0 && secondHalf < 0;
                out.add(s);
            }
        }
        // a -3 % stop: every trade that ended worse than -3 % would have been cut at -3 % (fees ignored)
        int big = 0; long bigSum = 0, gain = 0;
        for (Trade t : trades) {
            double p = t.pct();
            if (Double.isNaN(p) || p > -STOP_PCT || t.cost <= 0) continue;
            big++; bigSum += Math.round(t.pnl);
            gain += Math.round(-t.cost * STOP_PCT / 100.0 - t.pnl);
        }
        if (big >= 5 && gain > 0) {
            Suggestion s = new Suggestion();
            s.kind = "STOP"; s.bucket = "-" + (int) STOP_PCT + "%"; s.n = big; s.pnlOfThose = bigSum; s.gain = gain;
            s.consistent = false;
            out.add(s);
        }
        out.sort((x, y) -> Long.compare(y.gain, x.gain));
        // consistent ones first, then the rest, at most four
        List<Suggestion> ranked = new ArrayList<>();
        for (Suggestion s : out) if (s.consistent || "STOP".equals(s.kind)) ranked.add(s);
        for (Suggestion s : out) if (!s.consistent && !"STOP".equals(s.kind)) ranked.add(s);
        return ranked.size() > 4 ? new ArrayList<>(ranked.subList(0, 4)) : ranked;
    }
}
