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

    /** Text of the card row "보유 기간". gmo: the 16th session is the sell day; limit (other stock rules with a saved limit) 0 = none. */
    static String label(boolean gmo, int limit, LocalDate entry, LocalDate today) {
        int n = sessionIndex(entry, today);
        if (n < 1) return "";
        int sell = gmo ? GMO_SELL_SESSION : limit;
        if (sell < 1) return n + "거래일째";
        LocalDate due = sessionDate(entry, sell);
        String when = due == null ? "" : " (" + due.format(MD) + ")";
        String act = gmo ? "시초 매도" : "만기";
        if (n < sell) return n + "거래일째 · " + sell + "일째" + when + " " + act;
        if (n == sell) return n + "거래일째 · 오늘 매도일" + when;
        return n + "거래일째 · 매도일(" + sell + "일째" + when + ") 경과";
    }
}
