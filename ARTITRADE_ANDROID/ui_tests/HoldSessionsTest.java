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
        check(HoldSessions.label(true, 0, lsEntry, LocalDate.of(2026, 12, 4)).equals("12거래일째 · 16일째 (12-10) 시초 매도"), HoldSessions.label(true, 0, lsEntry, LocalDate.of(2026, 12, 4)));
        check(HoldSessions.label(true, 0, lsEntry, LocalDate.of(2026, 12, 10)).startsWith("16거래일째 · 오늘 매도일"), "sell day");
        check(HoldSessions.label(true, 0, lsEntry, LocalDate.of(2026, 12, 11)).contains("경과"), "overdue");
        // weekends are not counted: Friday buy, Monday = session 2
        check(HoldSessions.sessionIndex(LocalDate.of(2026, 12, 4), LocalDate.of(2026, 12, 7)) == 2, "weekend skipped");
        // 12-25 and 12-31 are closed
        check(HoldSessions.sessionIndex(LocalDate.of(2026, 12, 24), LocalDate.of(2026, 12, 28)) == 2, "12-25 closed");
        // the buy day itself, a future buy day, unknown buy day
        check(HoldSessions.label(false, 0, lsEntry, lsEntry).equals("1거래일째"), "no limit: only the count");
        check(HoldSessions.label(true, 0, null, lsEntry).isEmpty() && HoldSessions.label(true, 0, harimEntry, lsEntry).isEmpty(), "unknown / future");
        check(HoldSessions.label(false, 15, lsEntry, LocalDate.of(2026, 12, 4)).equals("12거래일째 · 15일째 (12-09) 만기"), HoldSessions.label(false, 15, lsEntry, LocalDate.of(2026, 12, 4)));
        System.out.println("HoldSessionsTest OK");
    }
}
