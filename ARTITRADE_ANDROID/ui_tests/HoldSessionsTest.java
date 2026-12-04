package com.artitrade.mobile;

import java.time.LocalDate;

public final class HoldSessionsTest {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    public static void main(String[] args) {
        LocalDate lsEntry = LocalDate.of(2026, 11, 19), harimEntry = LocalDate.of(2026, 11, 23);
        // the 12-04 export: LS네트웍스 12th session, 하림지주 10th; sell day = 16th session
        check(HoldSessions.sessionIndex(lsEntry, LocalDate.of(2026, 12, 4)) == 12, "LS 12-04 = session 12");
        check(HoldSessions.sessionIndex(harimEntry, LocalDate.of(2026, 12, 4)) == 10, "하림 12-04 = session 10");
        check(HoldSessions.sessionDate(lsEntry, 16).equals(LocalDate.of(2026, 12, 10)), "LS D+16 = 12-10");
        check(HoldSessions.sessionDate(harimEntry, 16).equals(LocalDate.of(2026, 12, 14)), "하림 D+16 = 12-14");
        long ms = HoldSessions.parseMillis("2026-11-19T09:05:00+09:00");
        long now = HoldSessions.parseMillis("2026-12-04T19:28:00+09:00");           // 15 d 10 h 23 min later
        check(HoldSessions.elapsed(ms, now).equals("15:10:23"), HoldSessions.elapsed(ms, now));
        check(HoldSessions.stockLabel(ms, now, true, 0).equals("15:10:23 (12/16)"), HoldSessions.stockLabel(ms, now, true, 0));
        check(HoldSessions.stockLabel(ms, now, false, 15).equals("15:10:23 (12/15)"), "stock rule with a saved limit");
        check(HoldSessions.stockLabel(ms, now, false, 0).equals("15:10:23 (12)"), "no limit: only the session number");
        check(HoldSessions.stockLabel(0, now, true, 0).isEmpty(), "unknown buy time");
        long sellDay = HoldSessions.parseMillis("2026-12-10T09:00:00+09:00");
        check(HoldSessions.stockLabel(ms, sellDay, true, 0).endsWith("(16/16)"), HoldSessions.stockLabel(ms, sellDay, true, 0));
        check(HoldSessions.stockLabel(ms, HoldSessions.parseMillis("2026-12-11T09:00:00+09:00"), true, 0).endsWith("(17/16)"), "after the sell day the count simply passes the limit");
        // coin: elapsed + days held / days allowed from hold_until
        long cBuy = HoldSessions.parseMillis("2026-12-04T08:00:00+09:00"), cNow = HoldSessions.parseMillis("2026-12-05T18:23:00+09:00");
        long until = HoldSessions.parseMillis("2026-12-06T20:00:00+09:00");              // 2.5 days after the buy
        check(HoldSessions.coinLabel(cBuy, cNow, until).equals("01:10:23 (1.4/2.5)"), HoldSessions.coinLabel(cBuy, cNow, until));
        check(HoldSessions.coinLabel(cBuy, cNow, 0).equals("01:10:23"), "no hold_until: elapsed only");
        check(HoldSessions.coinLabel(cBuy, cNow, HoldSessions.parseMillis("2026-12-07T08:00:00+09:00")).endsWith("(1.4/3)"), "whole days print without a decimal");
        check(HoldSessions.parseMillis("2026-12-04 08:00:00") == cBuy && HoldSessions.parseMillis("2026-12-04T08:00:00") == cBuy, "no offset = KST");
        check(HoldSessions.parseMillis("") == 0 && HoldSessions.parseMillis("null") == 0 && HoldSessions.parseMillis("garbage") == 0, "unreadable");
        // weekends are not counted: Friday buy, Monday = session 2
        check(HoldSessions.sessionIndex(LocalDate.of(2026, 12, 4), LocalDate.of(2026, 12, 7)) == 2, "weekend skipped");
        // 12-25 and 12-31 are closed
        check(HoldSessions.sessionIndex(LocalDate.of(2026, 12, 24), LocalDate.of(2026, 12, 28)) == 2, "12-25 closed");
        // the buy day itself, a future buy day, unknown buy day
        System.out.println("HoldSessionsTest OK");
    }
}
