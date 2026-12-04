package com.artitrade.mobile;

import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/**
 * 1.0.7 (owner 12-04): the holding period on a stock card is counted in KRX TRADING sessions (the engine's own unit), never in calendar days.
 * The buy day is session 1; the supply-demand (GMO) engine sells at the open of session 16 (`Settings.final_open_day = 16`, `D+16_OPEN`).
 * Pure JVM, display only; the closed days mirror `d_calendar.STATIC_CLOSED` (a test compares both lists).
 */
final class HoldSessions {
    static final ZoneId KST = ZoneId.of("Asia/Seoul");
    static final int GMO_SELL_SESSION = 16;
    static final String[] CLOSED = {"2026-10-09", "2026-12-25", "2026-12-31"};
    private static final Set<String> CLOSED_SET = new HashSet<>(Arrays.asList(CLOSED));
    private static final DateTimeFormatter MD = DateTimeFormatter.ofPattern("MM-dd");

    private HoldSessions() {}

    static boolean isSession(LocalDate d) {
        DayOfWeek w = d.getDayOfWeek();
        return w != DayOfWeek.SATURDAY && w != DayOfWeek.SUNDAY && !CLOSED_SET.contains(d.toString());
    }

    /** Sessions from the buy day (= 1) up to and including today; 0 when the buy day is after today or unknown. */
    static int sessionIndex(LocalDate entry, LocalDate today) {
        if (entry == null || today == null || today.isBefore(entry)) return 0;
        int n = 0;
        LocalDate d = entry;
        for (int i = 0; i < 800 && !d.isAfter(today); i++, d = d.plusDays(1)) if (isSession(d)) n++;
        return n;
    }

    /** Calendar date of the n-th session counted from the buy day (the buy day is session 1). */
    static LocalDate sessionDate(LocalDate entry, int n) {
        if (entry == null || n < 1) return null;
        int c = 0;
        LocalDate d = entry;
        for (int i = 0; i < 2000; i++, d = d.plusDays(1)) {
            if (isSession(d) && ++c == n) return d;
        }
        return null;
    }

    static LocalDate dayOf(long millis) {
        return millis <= 0 ? null : Instant.ofEpochMilli(millis).atZone(KST).toLocalDate();
    }

    /** "DD:HH:MM" elapsed between two instants (days : hours : minutes), "" when unknown. */
    static String elapsed(long fromMillis, long toMillis) {
        if (fromMillis <= 0 || toMillis < fromMillis) return "";
        long minutes = (toMillis - fromMillis) / 60000L;
        return String.format(java.util.Locale.ROOT, "%02d:%02d:%02d", minutes / 1440L, (minutes % 1440L) / 60L, minutes % 60L);
    }

    /** Stock card, 1.1.0 (owner 12-04): "DD:HH:MM (n/limit)" - n = the trading session of today (buy day = 1), limit = 16 for supply-demand, a saved hold limit for other rules, none = "(n)". */
    static String stockLabel(long boughtMillis, long nowMillis, boolean gmo, int limit) {
        String time = elapsed(boughtMillis, nowMillis);
        if (time.isEmpty()) return "";
        int n = sessionIndex(dayOf(boughtMillis), dayOf(nowMillis));
        int sell = gmo ? GMO_SELL_SESSION : limit;
        if (n < 1) return time;
        return time + " (" + n + (sell >= 1 ? "/" + sell : "") + ")";
    }

    /** Coin card: "DD:HH:MM (days held / days allowed)" from the position's own hold_until; without it only the elapsed time. */
    static String coinLabel(long boughtMillis, long nowMillis, long holdUntilMillis) {
        String time = elapsed(boughtMillis, nowMillis);
        if (time.isEmpty()) return "";
        if (holdUntilMillis <= boughtMillis) return time;
        double held = (nowMillis - boughtMillis) / 86400000.0, allowed = (holdUntilMillis - boughtMillis) / 86400000.0;
        return time + " (" + days(held) + "/" + days(allowed) + ")";
    }

    private static String days(double d) {
        double r = Math.round(d * 10.0) / 10.0;
        return r == Math.rint(r) ? String.valueOf((long) r) : String.format(java.util.Locale.ROOT, "%.1f", r);
    }

    /** Epoch millis of an ISO date-time as the ledger writes it (offset, or KST when none); 0 when unreadable. */
    static long parseMillis(String text) {
        if (text == null || text.trim().isEmpty() || "null".equalsIgnoreCase(text.trim())) return 0L;
        String t = text.trim().replace(' ', 'T');
        try {
            return java.time.OffsetDateTime.parse(t).toInstant().toEpochMilli();
        } catch (Exception ignored) { }
        try {
            return java.time.LocalDateTime.parse(t.length() > 19 && !t.contains("+") && !t.endsWith("Z") ? t.substring(0, 19) : t).atZone(KST).toInstant().toEpochMilli();
        } catch (Exception ignored) { }
        return 0L;
    }
}
