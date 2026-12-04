package com.artitrade.mobile;

public final class ShadowShortSummaryTest {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    public static void main(String[] args) {
        String json = "{\"version\":\"SHORT_SHADOW_V108\",\"updated_at\":\"2026-12-05T10:00:00+09:00\","
            + "\"link\":{\"last_ok_at\":\"2026-12-05T09:59:00+09:00\",\"errors\":2,\"last_error\":\"HTTP 403\",\"universe\":50,\"bars_keys\":150},"
            + "\"counts\":{\"signals\":9,\"fills\":4,\"exits\":12,\"expired\":3,\"pending\":1,\"open\":1},"
            + "\"all\":{\"LONG\":{\"n\":4,\"win_rate\":25.0,\"avg\":-0.9,\"sum\":-3.6,\"profit_factor\":0.4,\"hold_min\":55.0,\"ambiguous\":1},"
            + "\"SHORT_SAME\":{\"n\":4,\"win_rate\":50.0,\"avg\":0.6,\"sum\":2.4,\"profit_factor\":null,\"hold_min\":40.0,\"ambiguous\":0},"
            + "\"SHORT_MIRROR\":{\"n\":4,\"win_rate\":50.0,\"avg\":1.4,\"sum\":5.6,\"profit_factor\":2.0,\"hold_min\":70.0,\"ambiguous\":1},"
            + "\"LONG_FULL\":{\"n\":4,\"win_rate\":25.0,\"avg\":-0.5,\"sum\":-2.0,\"profit_factor\":0.6,\"hold_min\":90.0,\"ambiguous\":0},"
            + "\"SHORT_FULL\":{\"n\":4,\"win_rate\":75.0,\"avg\":0.9,\"sum\":3.6,\"profit_factor\":3.0,\"hold_min\":95.0,\"ambiguous\":0}},"
            + "\"by_kind\":{\"reference\":{\"LONG\":{\"n\":2,\"win_rate\":0.0,\"avg\":-1.5,\"sum\":-3.0,\"profit_factor\":null,\"hold_min\":10.0,\"ambiguous\":0}},\"ma\":{}},"
            + "\"by_frame\":{\"5m\":{\"LONG\":{\"n\":0}}},"
            + "\"recent\":[{\"symbol\":\"ETHUSDT\",\"kind\":\"reference\",\"frame\":\"5m\",\"at\":\"2026-12-05T09:40:00+09:00\",\"net\":{\"LONG\":-3.4,\"SHORT_SAME\":1.9,\"SHORT_MIRROR\":null,\"SHORT_FULL\":0.8}}],"
            + "\"active\":[]}";
        ShadowShortSummary s = ShadowShortSummary.parse(json);
        check(s != null, "parses");
        check(s.signals == 9 && s.fills == 4 && s.exits == 12 && s.expired == 3 && s.pending == 1 && s.open == 1, "counts");
        check(s.errors == 2 && s.lastError.equals("HTTP 403") && s.universe == 50, "link");
        ShadowShortSummary.Leg l = s.all("LONG");
        check(l.n == 4 && l.winRate == 25.0 && l.avg == -0.9 && l.ambiguous == 1 && l.profitFactor == 0.4, "long leg");
        check(Double.isNaN(s.all("SHORT_SAME").profitFactor), "null profit factor is NaN, not 0");
        check(s.kind("reference", "LONG").n == 2 && s.kind("ma", "LONG").n == 0 && s.frame("5m", "LONG").n == 0, "groups");
        check(s.ambiguousTotal() == 2, "ambiguous total");
        check(s.bestLeg() == 2, "best leg is the role-swap short");
        check(s.bestLeg(0, 3) == 2 && s.bestLeg(3, 6) == 4, "best leg inside each group");
        check(s.all("SHORT_FULL").n == 4 && s.all("LONG_FULL").avg == -0.5 && ShadowShortSummary.LEGS.length == 6 && ShadowShortSummary.TITLES.length == 6 && ShadowShortSummary.TITLES[2].equals("전매 거울(숏)") && ShadowShortSummary.TITLES[5].equals("분할 거울(숏)"), "full legs");
        check(s.recent.size() == 1 && s.recent.get(0).net[1] == 1.9 && Double.isNaN(s.recent.get(0).net[2]) && s.recent.get(0).net[4] == 0.8 && Double.isNaN(s.recent.get(0).net[3]) && Double.isNaN(s.recent.get(0).net[5]), "recent trade with missing legs");
        long ok = java.time.OffsetDateTime.parse("2026-12-05T09:59:00+09:00").toInstant().toEpochMilli();
        check(s.linkState(ok + 60000L).equals("OK") && s.linkState(ok + 600000L).equals("STALE"), "link state");
        check(ShadowShortSummary.parse("{not json") == null && ShadowShortSummary.read(new java.io.File("/nonexistent/x.json")) == null, "missing / broken file = no data");
        ShadowShortSummary empty = ShadowShortSummary.parse("{}");
        check(empty != null && empty.bestLeg() == -1 && empty.linkState(0).equals("NONE") && empty.all("LONG").n == 0, "empty summary");
        System.out.println("ShadowShortSummaryTest OK");
    }
}
