package com.artitrade.mobile;

import java.time.Instant;
import java.time.LocalDate;
import java.time.YearMonth;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 0.9.9 (#222): realized profit per KST calendar day (00:00-23:59), from the SELL rows of the ledgers.
 *
 * A SELL counts on the day of its fill the moment the ledger holds it. The figure is the row's own net result
 * (after fees and tax), never a recomputation. Pure JVM, no Android class.
 */
final class DailyProfitV0990 {
    private DailyProfitV0990() {}

    static final class Day {
        long sum;
        int sells;
        int wins;
        int losses;
        void add(double pnl) {
            sum += Math.round(pnl);
            sells++;
            if (pnl > 0) wins++;
            else if (pnl < 0) losses++;
        }
    }

    private static final String[] TIME_KEYS = {"filled_at", "executed_at", "fill_time", "trade_time", "exit_at", "sold_at",
        "closed_at", "ts", "time", "at", "timestamp", "created_at"};
    private static final String[] PNL_KEYS = {"net_profit", "net_realized", "net_pnl", "pnl", "profit"};

    static long rowTime(JSONObject row) {
        for (String key : TIME_KEYS) {
            if (!row.has(key) || row.isNull(key)) continue;
            long t = RealizedTrend.time(row.opt(key));
            if (t > 0) return t;
        }
        return 0L;
    }

    static boolean isSell(JSONObject row) {
        String side = row.optString("side", row.optString("type", "")).toUpperCase(Locale.ROOT);
        return side.contains("SELL") || side.contains("매도");
    }

    static double pnl(JSONObject row) {
        for (String key : PNL_KEYS) {
            if (!row.has(key) || row.isNull(key)) continue;
            Object v = row.opt(key);
            if (v instanceof Number) return ((Number) v).doubleValue();
            try {
                return Double.parseDouble(String.valueOf(v).replace(",", ""));
            } catch (Exception ignored) {
            }
        }
        return Double.NaN;
    }

    static LocalDate kstDay(long millis) {
        return Instant.ofEpochMilli(millis).atZone(RealizedTrend.KST).toLocalDate();
    }

    /** Adds every SELL row with a known time and result to the map; rows without either are not guessed. Returns the number added. */
    static int add(Map<LocalDate, Day> days, JSONArray executions) {
        int added = 0;
        if (days == null || executions == null) return 0;
        for (int i = 0; i < executions.length(); i++) {
            JSONObject row = executions.optJSONObject(i);
            if (row == null || !isSell(row)) continue;
            double value = pnl(row);
            long at = rowTime(row);
            if (Double.isNaN(value) || Double.isInfinite(value) || at <= 0) continue;
            days.computeIfAbsent(kstDay(at), k -> new Day()).add(value);
            added++;
        }
        return added;
    }

    static Map<YearMonth, Day> monthly(Map<LocalDate, Day> days) {
        Map<YearMonth, Day> out = new TreeMap<>();
        for (Map.Entry<LocalDate, Day> e : days.entrySet()) {
            Day m = out.computeIfAbsent(YearMonth.from(e.getKey()), k -> new Day());
            m.sum += e.getValue().sum;
            m.sells += e.getValue().sells;
            m.wins += e.getValue().wins;
            m.losses += e.getValue().losses;
        }
        return out;
    }

    /** Short signed KRW for a calendar cell: +1.2만, -35만, +120, 1.2억. */
    static String compact(long won) {
        if (won == 0) return "0";
        long abs = Math.abs(won);
        String sign = won > 0 ? "+" : "-";
        if (abs >= 100_000_000L) return sign + trim(abs / 100_000_000.0) + "억";
        if (abs >= 10_000L) return sign + trim(abs / 10_000.0) + "만";
        return sign + abs;
    }

    private static String trim(double v) {
        String s = v >= 100 ? String.format(Locale.ROOT, "%.0f", v) : String.format(Locale.ROOT, "%.1f", v);
        return s.endsWith(".0") ? s.substring(0, s.length() - 2) : s;
    }
}
