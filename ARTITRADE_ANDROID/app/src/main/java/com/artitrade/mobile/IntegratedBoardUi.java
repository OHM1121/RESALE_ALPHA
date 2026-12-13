package com.artitrade.mobile;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.PathInterpolator;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.Locale;
import java.util.Map;

/**
 * 1.1.8 (#243): the integrated dashboard drawn per strategy, in three groups (stock / coin on Upbit / coin virtual short on Bybit). Each strategy is a
 * tile: name, result (glides), result bar on one common scale, win-rate ring, closed trades, held positions. The two short strategies show their six
 * rules as six result columns, so a rule can be compared with the others at a glance. Shapes and numbers only. Presentation only: all numbers come from
 * the same Stats / hub record the strategy pages use; nothing is written. Motion (rise-in once per visit, values gliding from the last shown value,
 * rings / bars / columns growing) is skipped when the system animation scale is 0.
 */
final class IntegratedBoardUi {
    interface Host {
        void open(String market, String strategy);

        /** 1.3.2 (R25): a group of the home can be folded with its 접기 / 펼치기 button; the state is kept by the host. */
        default boolean folded(String groupKey) { return false; }

        default void fold(String groupKey, boolean folded) { }
    }

    static final class Tile {
        String market = "", strategy = "", title = "";
        double total = Double.NaN, realized = Double.NaN, unrealized = Double.NaN, win = Double.NaN;
        double vault = Double.NaN;                               // 1.7.4: 스와핑 금고 (the 20 % of month profits set aside); NaN = the strategy has none
        int closed = 0, held = 0;
        boolean error = false;
        JSONObject ruleSummary;                                  // short strategies only
    }

    static final class Group {
        String title = "";
        int accent = Color.WHITE;
        final ArrayList<Tile> tiles = new ArrayList<>();
    }

    private static final int WIN_BAR_DP = 64;                     // 1.4.2 (owner): the win-rate bar is half of its old length

    private static final String[] RULES = {"LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"};
    private static final String[] RULE_TOP = {"전매", "전매", "전매", "분할", "분할", "분할"};
    private static final String[] RULE_BOTTOM = {"롱·참고", "기존", "거울", "롱·참고", "기존", "거울"};
    private static final boolean[] RULE_REF = {true, false, false, true, false, false};   // the long rules are the reference line, drawn grey and never part of the result

    private final Context c;
    private final Map<String, Float> memory;
    private final Host host;
    private final boolean animate;
    private final boolean entrance;
    private final float density;
    private final LinearLayout root;
    private int riseIndex = 0;

    IntegratedBoardUi(Context context, double total, double realized, double unrealized, double vault, boolean complete, String incompleteText, ArrayList<Group> groups,
                      Map<String, Float> memory, Host host, View underHero) {
        this.c = context;
        this.memory = memory;
        this.host = host;
        this.density = context.getResources().getDisplayMetrics().density;
        float scale = 1f;
        try {
            scale = Settings.Global.getFloat(context.getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
        } catch (Exception ignored) { }
        this.animate = scale > 0f;
        this.entrance = !memory.containsKey("entered");
        memory.put("entered", 1f);
        root = new LinearLayout(context);
        root.setOrientation(LinearLayout.VERTICAL);
        double scaleMax = 1d;
        for (Group g : groups) for (Tile t : g.tiles) {
            if (!Double.isNaN(t.total)) scaleMax = Math.max(scaleMax, Math.abs(t.total));
            if (t.ruleSummary != null) for (String r : RULES) {
                JSONObject s = t.ruleSummary.optJSONObject(r);
                if (s != null) scaleMax = Math.max(scaleMax, Math.abs(s.optDouble("net_krw", 0d)));
            }
        }
        hero(total, realized, unrealized, vault, complete, incompleteText);
        if (underHero != null) {                                           // 1.4.2 (owner): the line chart sits directly under the result card
            LinearLayout.LayoutParams ul = new LinearLayout.LayoutParams(-1, -2);
            ul.setMargins(0, 0, 0, dp(6));
            root.addView(underHero, ul);
            rise(underHero);
        }
        for (Group g : groups) group(g, scaleMax);
    }

    View view() { return root; }

    // ------------------------------------------------------------------ helpers
    private int dp(float v) { return (int) (v * density + .5f); }

    private TextView tv(String text, float sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setIncludeFontPadding(false);
        t.setGravity(Gravity.CENTER_VERTICAL);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        return t;
    }

    static String signed(double v) {
        long r = Math.round(v);
        return (r > 0 ? "+" : "") + NumberFormat.getIntegerInstance(Locale.KOREA).format(r);
    }

    private static int tone(double v, boolean known) {
        return !known ? PremiumUi.MUTED : v > 0 ? PremiumUi.PROFIT : v < 0 ? PremiumUi.LOSS : PremiumUi.TEXT;
    }

    private void glide(final TextView t, final String key, final double to, final String suffix) {
        Float last = memory.get(key);
        final double from = last == null ? 0d : last;
        memory.put(key, (float) to);
        t.setText(signed(to) + suffix);
        if (!animate || Math.abs(from - to) < 0.5d) return;
        ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
        a.setDuration(650);
        a.setInterpolator(new DecelerateInterpolator(1.6f));
        a.addUpdateListener(v -> t.setText(signed(from + (to - from) * (float) v.getAnimatedValue()) + suffix));
        a.start();
    }

    /** Entrance once per visit: fade, short lift and a very small scale-up on a soft ease-out curve, one block after the other. */
    private void rise(View v) {
        int index = riseIndex++;
        if (!animate || !entrance) return;
        v.setAlpha(0f);
        v.setTranslationY(dp(14));
        v.setScaleX(0.975f);
        v.setScaleY(0.975f);
        v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setStartDelay(Math.min(index, 14) * 50L).setDuration(460)
            .setInterpolator(new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)).start();
    }

    // ------------------------------------------------------------------ hero
    private void hero(double total, double realized, double unrealized, double vault, boolean complete, String incompleteText) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(12), dp(16), dp(12));
        box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 16));
        TextView value = tv(complete ? "0" : incompleteText, 32, tone(total, complete), true);
        value.setSingleLine(true);
        if (complete) glide(value, "hero|total", total, "원");
        box.addView(value, new LinearLayout.LayoutParams(-1, dp(42)));
        LinearLayout pills = new LinearLayout(c);
        pills.setGravity(Gravity.CENTER_VERTICAL);
        pills.addView(pill("확정", realized, "hero|realized"), new LinearLayout.LayoutParams(0, dp(30), 1f));
        LinearLayout.LayoutParams pl = new LinearLayout.LayoutParams(0, dp(30), 1f);
        pl.setMargins(dp(8), 0, 0, 0);
        pills.addView(pill("보유", unrealized, "hero|unrealized"), pl);
        if (!Double.isNaN(vault)) {                                         // 1.7.4 (owner): 확정 / 보유 / 금고 - the money set aside leaves 확정 and lives in 금고
            LinearLayout.LayoutParams vl = new LinearLayout.LayoutParams(0, dp(30), 1f);
            vl.setMargins(dp(8), 0, 0, 0);
            pills.addView(pill("금고", vault, "hero|vault"), vl);
        }
        LinearLayout.LayoutParams pp = new LinearLayout.LayoutParams(-1, dp(30));
        pp.setMargins(0, dp(6), 0, 0);
        box.addView(pills, pp);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(0, dp(6), 0, dp(4));
        root.addView(box, lp);
        rise(box);
    }

    private View pill(String label, double v, String key) {
        boolean known = !Double.isNaN(v);
        int color = tone(v, known);
        LinearLayout p = new LinearLayout(c);
        p.setGravity(Gravity.CENTER_VERTICAL);
        p.setPadding(dp(9), 0, dp(9), 0);
        p.setBackground(PremiumUi.rounded(c, (color & 0x00FFFFFF) | 0x1C000000, (color & 0x00FFFFFF) | 0x4D000000, 15));
        // 1.7.6 (owner): no round icon in front of the label - with three pills (확정 / 보유 / 금고) the label must stay on ONE line
        TextView l = tv(label, 12, PremiumUi.MUTED, false);
        l.setSingleLine(true);
        l.setEllipsize(null);
        LinearLayout.LayoutParams ll = new LinearLayout.LayoutParams(-2, -1);        // the label keeps its own width: it can never wrap into a column
        ll.setMargins(0, 0, dp(6), 0);
        p.addView(l, ll);
        TextView n = tv("—", 13, color, true);
        n.setSingleLine(true);
        n.setGravity(Gravity.CENTER_VERTICAL | Gravity.END);
        if (known) glide(n, key, v, "원");
        p.addView(n, new LinearLayout.LayoutParams(0, -1, 1f));
        return p;
    }

    // ------------------------------------------------------------------ groups
    private void group(Group g, double scaleMax) {
        double sum = 0;
        boolean any = false;
        for (Tile t : g.tiles) if (!Double.isNaN(t.total)) {
            sum += t.total;
            any = true;
        }
        LinearLayout head = new LinearLayout(c);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.setPadding(dp(4), dp(10), dp(4), dp(5));
        View bar = new View(c);
        bar.setBackground(PremiumUi.rounded(c, g.accent, Color.TRANSPARENT, 2));
        head.addView(bar, new LinearLayout.LayoutParams(dp(4), dp(18)));
        TextView name = tv(g.title, 15, PremiumUi.TEXT, true);
        LinearLayout.LayoutParams nl = new LinearLayout.LayoutParams(0, dp(22), 1f);
        nl.setMargins(dp(8), 0, 0, 0);
        head.addView(name, nl);
        TextView total = tv("—", 15, tone(sum, any), true);
        total.setSingleLine(true);
        if (any) glide(total, "group|" + g.title, sum, "원");
        head.addView(total, new LinearLayout.LayoutParams(-2, dp(22)));
        final String foldKey = g.title;
        final boolean folded = host.folded(foldKey);
        TextView pill = tv(folded ? "펼치기 ▾" : "접기 ▴", 11, folded ? Color.rgb(176, 190, 208) : Color.rgb(8, 12, 18), true);
        pill.setGravity(Gravity.CENTER);
        pill.setSingleLine(true);
        pill.setPadding(dp(9), 0, dp(9), 0);
        pill.setBackground(PremiumUi.rounded(c, folded ? Color.rgb(12, 16, 22) : g.accent, g.accent, 13));
        pill.setContentDescription(g.title + (folded ? " 펼치기" : " 접기"));
        pill.setOnClickListener(v -> host.fold(foldKey, !folded));
        PremiumUi.tapMotion(pill);
        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(-2, dp(26));
        pillLp.setMargins(dp(8), 0, 0, 0);
        head.addView(pill, pillLp);
        root.addView(head, new LinearLayout.LayoutParams(-1, -2));
        rise(head);
        View rule = new View(c);
        rule.setBackgroundColor(PremiumUi.LINE);
        LinearLayout.LayoutParams ruleLp = new LinearLayout.LayoutParams(-1, Math.max(1, dp(1)));
        ruleLp.setMargins(0, 0, 0, dp(6));
        root.addView(rule, ruleLp);
        double groupMax = 10000d;                                          // won; a tiny result draws no bar, the amount is written anyway
        for (Tile t : g.tiles) {
            if (t.ruleSummary != null) continue;
            if (!Double.isNaN(t.realized)) groupMax = Math.max(groupMax, Math.abs(t.realized));
            if (!Double.isNaN(t.unrealized)) groupMax = Math.max(groupMax, Math.abs(t.unrealized));
        }
        if (folded) {                                                      // 1.4.2 (owner): a folded group still shows its 확정 / 보유 bars
            double sr = 0, su = 0;
            boolean kr = false, ku = false;
            for (Tile t : g.tiles) {
                if (t.ruleSummary != null) continue;
                if (!Double.isNaN(t.realized)) { sr += t.realized; kr = true; }
                if (!Double.isNaN(t.unrealized)) { su += t.unrealized; ku = true; }
            }
            double foldMax = Math.max(10000d, Math.max(Math.abs(sr), Math.abs(su)));
            LinearLayout box = new LinearLayout(c);
            box.setOrientation(LinearLayout.VERTICAL);
            box.setPadding(dp(12), dp(7), dp(12), dp(7));
            box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 14));
            box.addView(amountLine("확정", kr ? sr : Double.NaN, "frbar|" + g.title, foldMax, 100), new LinearLayout.LayoutParams(-1, dp(22)));
            LinearLayout.LayoutParams hl = new LinearLayout.LayoutParams(-1, dp(22));
            hl.setMargins(0, dp(2), 0, 0);
            box.addView(amountLine("보유", ku ? su : Double.NaN, "fhbar|" + g.title, foldMax, 100), hl);
            LinearLayout.LayoutParams bl = new LinearLayout.LayoutParams(-1, -2);
            bl.setMargins(0, 0, 0, dp(4));
            root.addView(box, bl);
            rise(box);
            return;
        }
        for (Tile a : g.tiles) {
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.setMargins(0, 0, 0, dp(a.ruleSummary != null ? 6 : 4));
            View v = a.ruleSummary != null ? shortTile(a, g.accent, scaleMax) : strategyRow(a, g.accent, groupMax);
            root.addView(v, lp);
            rise(v);
        }
    }

    private LinearLayout shell(final Tile t) { return shell(t, 10); }

    private LinearLayout shell(final Tile t, int verticalDp) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(12), dp(verticalDp), dp(12), dp(verticalDp));
        box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 14));
        box.setClickable(true);
        box.setOnClickListener(v -> host.open(t.market, t.strategy));
        PremiumUi.tapMotion(box);
        return box;
    }

    /** 1.3.2 (R25, owner sketch 2026-12-06): one compact row per strategy. Left: name (+ number of holdings), a thin win-rate bar and its text.
     *  Right: 확정 and 보유 bars (profit to the right, loss to the left) with their amounts in won. A strategy with nothing to show is a single line. */
    private View strategyRow(Tile t, int accent, double groupMax) {
        boolean known = !Double.isNaN(t.total);
        boolean idle = !t.error && t.closed == 0 && t.held == 0 && (!known || Math.abs(t.total) < 0.5d);
        LinearLayout box = shell(t, idle ? 6 : 8);
        if (idle) {
            LinearLayout one = new LinearLayout(c);
            one.setGravity(Gravity.CENTER_VERTICAL);
            TextView n = tv(t.title, 13, PremiumUi.TEXT, true);
            n.setSingleLine(true);
            one.addView(n, new LinearLayout.LayoutParams(0, dp(20), 1f));
            one.addView(tv("거래 없음", 11, PremiumUi.MUTED, false), new LinearLayout.LayoutParams(-2, dp(20)));
            box.addView(one, new LinearLayout.LayoutParams(-1, dp(20)));
            return box;
        }
        LinearLayout line = new LinearLayout(c);
        line.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout left = new LinearLayout(c);
        left.setOrientation(LinearLayout.VERTICAL);
        LinearLayout nameLine = new LinearLayout(c);
        nameLine.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = tv(t.title, 13, PremiumUi.TEXT, true);
        name.setSingleLine(true);
        nameLine.addView(name, new LinearLayout.LayoutParams(-2, dp(18)));
        if (t.held > 0) {
            TextView held = tv(String.valueOf(t.held), 10, Color.rgb(8, 12, 18), true);
            held.setGravity(Gravity.CENTER);
            held.setBackground(PremiumUi.rounded(c, accent, Color.TRANSPARENT, 8));
            held.setContentDescription("보유 " + t.held + "건");
            LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(dp(16), dp(16));
            hp.setMargins(dp(5), 0, 0, 0);
            nameLine.addView(held, hp);
        }
        left.addView(nameLine, new LinearLayout.LayoutParams(-1, dp(18)));
        WinBar winBar = new WinBar(c);
        winBar.set(Double.isNaN(t.win) ? -1f : (float) t.win, accent);
        LinearLayout.LayoutParams wb = new LinearLayout.LayoutParams(dp(WIN_BAR_DP), dp(4));      // 1.4.2 (owner): half as long as before
        wb.setMargins(0, dp(3), dp(8), dp(3));
        left.addView(winBar, wb);
        String winText = t.error ? "조회 오류" : (Double.isNaN(t.win) ? "승률 —" : "승률 " + Math.round(t.win) + "%") + " · " + t.closed + "건";
        TextView sub = tv(winText, 10, t.error ? PremiumUi.LOSS : PremiumUi.MUTED, false);
        sub.setSingleLine(true);
        left.addView(sub, new LinearLayout.LayoutParams(-1, dp(14)));
        line.addView(left, new LinearLayout.LayoutParams(0, -2, 0.31f));
        LinearLayout right = new LinearLayout(c);
        right.setOrientation(LinearLayout.VERTICAL);
        right.addView(amountLine("확정", t.realized, "rbar|" + t.market + "|" + t.strategy, groupMax), new LinearLayout.LayoutParams(-1, dp(22)));
        LinearLayout.LayoutParams hl = new LinearLayout.LayoutParams(-1, dp(22));
        hl.setMargins(0, dp(2), 0, 0);
        right.addView(amountLine("보유", t.unrealized, "hbar|" + t.market + "|" + t.strategy, groupMax), hl);
        if (!Double.isNaN(t.vault)) {                                       // 1.7.4: the 스와핑 tile carries its 금고 line
            LinearLayout.LayoutParams vl = new LinearLayout.LayoutParams(-1, dp(22));
            vl.setMargins(0, dp(2), 0, 0);
            right.addView(amountLine("금고", t.vault, "vbar|" + t.market + "|" + t.strategy, groupMax), vl);
        }
        line.addView(right, new LinearLayout.LayoutParams(0, -2, 0.69f));
        box.addView(line, new LinearLayout.LayoutParams(-1, -2));
        return box;
    }

    /** label + diverging bar + the amount in won (the amount is written even when the bar is too short to see). */
    private View amountLine(String label, double v, String key, double scale) { return amountLine(label, v, key, scale, 78); }

    private View amountLine(String label, double v, String key, double scale, int amountDp) {
        boolean known = !Double.isNaN(v);
        LinearLayout l = new LinearLayout(c);
        l.setGravity(Gravity.CENTER_VERTICAL);
        l.addView(tv(label, 10, PremiumUi.MUTED, false), new LinearLayout.LayoutParams(dp(24), -1));
        IntegratedBoardUi.Bar bar = new IntegratedBoardUi.Bar(c);
        float target = known ? (float) Math.max(-1d, Math.min(1d, v / scale)) : 0f;
        Float last = memory.get(key);
        bar.set(last == null ? 0f : last, target, animate);
        memory.put(key, target);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, dp(6), 1f);
        bp.setMargins(dp(2), 0, dp(6), 0);
        l.addView(bar, bp);
        TextView amount = tv("—", 12, tone(v, known), true);
        amount.setSingleLine(true);
        amount.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        if (known) glide(amount, key + "|v", v, "원");
        l.addView(amount, new LinearLayout.LayoutParams(dp(amountDp), -1));
        return l;
    }

    /** Thin one-sided bar: the win rate (0..100 %), empty when there is no closed trade (-1). */
    static final class WinBar extends View {
        private float pct = -1f;
        private int accent = Color.WHITE;
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        WinBar(Context context) {
            super(context);
            track.setColor(Color.rgb(28, 35, 46));
        }

        void set(float percent, int accentColor) {
            pct = percent;
            accent = accentColor;
            invalidate();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight(), rad = h / 2f;
            r.set(0, 0, w, h);
            canvas.drawRoundRect(r, rad, rad, track);
            if (pct > 0f) {
                fill.setColor(pct >= 50f ? PremiumUi.PROFIT : pct >= 35f ? PremiumUi.WAIT : PremiumUi.LOSS);
                r.set(0, 0, Math.max(h, w * Math.min(100f, pct) / 100f), h);
                canvas.drawRoundRect(r, rad, rad, fill);
            }
        }
    }

    private View shortTile(Tile t, int accent, double scaleMax) {
        LinearLayout box = shell(t);
        LinearLayout top = new LinearLayout(c);
        top.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout titles = new LinearLayout(c);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView name = tv(t.title, 14, PremiumUi.TEXT, true);
        name.setSingleLine(true);
        titles.addView(name, new LinearLayout.LayoutParams(-1, dp(20)));
        boolean known = !Double.isNaN(t.total);
        TextView value = tv(known ? "0" : "—", 22, tone(t.total, known), true);
        value.setSingleLine(true);
        if (known) glide(value, "tile|" + t.market + "|" + t.strategy, t.total, "원");
        titles.addView(value, new LinearLayout.LayoutParams(-1, dp(30)));
        top.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));
        LinearLayout nums = new LinearLayout(c);
        nums.setOrientation(LinearLayout.VERTICAL);
        nums.setGravity(Gravity.END);
        TextView closed = tv(t.closed + "건", 13, PremiumUi.TEXT, true);
        closed.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        nums.addView(closed, new LinearLayout.LayoutParams(-2, dp(17)));
        TextView held = tv(t.held > 0 ? "진행 " + t.held : "진행 0", 10, PremiumUi.MUTED, false);
        held.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        nums.addView(held, new LinearLayout.LayoutParams(-2, dp(14)));
        LinearLayout.LayoutParams np = new LinearLayout.LayoutParams(-2, -2);
        np.setMargins(0, 0, dp(10), 0);
        top.addView(nums, np);
        Ring ring = new Ring(c);
        Float lastWin = memory.get("ring|" + t.market + "|" + t.strategy);
        float winNow = Double.isNaN(t.win) ? -1f : (float) t.win;
        ring.set(lastWin == null ? 0f : lastWin, winNow, animate, accent);
        memory.put("ring|" + t.market + "|" + t.strategy, Math.max(0f, winNow));
        top.addView(ring, new LinearLayout.LayoutParams(dp(40), dp(40)));
        box.addView(top, new LinearLayout.LayoutParams(-1, dp(52)));
        RuleColumns cols = new RuleColumns(c);
        double[] vals = new double[RULES.length];
        long[] counts = new long[RULES.length];
        for (int i = 0; i < RULES.length; i++) {
            JSONObject s = t.ruleSummary.optJSONObject(RULES[i]);
            vals[i] = s == null ? 0d : s.optDouble("net_krw", 0d);
            counts[i] = s == null ? 0 : s.optLong("closed", 0);
        }
        String id = t.market + "|" + t.strategy;
        float[] from = new float[RULES.length];
        for (int i = 0; i < RULES.length; i++) {
            Float f = memory.get("col|" + id + "|" + i);
            from[i] = f == null ? 0f : f;
            memory.put("col|" + id + "|" + i, (float) vals[i]);
        }
        cols.set(vals, counts, from, scaleMax, accent, animate);
        LinearLayout.LayoutParams cl = new LinearLayout.LayoutParams(-1, dp(112));
        cl.setMargins(0, dp(6), 0, 0);
        box.addView(cols, cl);
        return box;
    }

    // ------------------------------------------------------------------ views
    /** Thin diverging bar on the common scale. */
    static final class Bar extends View {
        private float shown;
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint mid = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        Bar(Context context) {
            super(context);
            track.setColor(Color.rgb(22, 28, 38));
            mid.setColor(Color.rgb(70, 82, 100));
            mid.setStrokeWidth(2f);
        }

        void set(float from, float to, boolean animate) {
            shown = animate ? from : to;
            invalidate();
            if (!animate || Math.abs(from - to) < 0.002f) {
                shown = to;
                return;
            }
            ValueAnimator a = ValueAnimator.ofFloat(from, to);
            a.setDuration(720);
            a.setInterpolator(new DecelerateInterpolator(1.7f));
            a.addUpdateListener(v -> {
                shown = (float) v.getAnimatedValue();
                invalidate();
            });
            a.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight(), rad = h / 2f;
            r.set(0, 0, w, h);
            canvas.drawRoundRect(r, rad, rad, track);
            float cx = w / 2f, len = Math.abs(shown) * (w / 2f);
            if (len > 0.5f) {
                fill.setColor(shown >= 0 ? PremiumUi.PROFIT : PremiumUi.LOSS);
                if (shown >= 0) r.set(cx, 0, cx + len, h);
                else r.set(cx - len, 0, cx, h);
                canvas.drawRoundRect(r, rad, rad, fill);
            }
            canvas.drawLine(cx, 1, cx, h - 1, mid);
        }
    }

    /** Win-rate ring with the percentage inside; empty grey ring when there is no closed trade. */
    static final class Ring extends View {
        private float shown;
        private float target = -1f;
        private int accent = Color.WHITE;
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint arc = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        Ring(Context context) {
            super(context);
            float d = context.getResources().getDisplayMetrics().density;
            track.setStyle(Paint.Style.STROKE);
            track.setStrokeWidth(4f * d);
            track.setColor(Color.rgb(28, 35, 46));
            arc.setStyle(Paint.Style.STROKE);
            arc.setStrokeWidth(4f * d);
            arc.setStrokeCap(Paint.Cap.ROUND);
            text.setTextAlign(Paint.Align.CENTER);
            text.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
            text.setTextSize(10f * d);
        }

        void set(float from, float to, boolean animate, int accentColor) {
            accent = accentColor;
            target = to;
            float end = Math.max(0f, to);
            shown = animate ? from : end;
            invalidate();
            if (!animate || Math.abs(from - end) < 0.5f) {
                shown = end;
                return;
            }
            ValueAnimator a = ValueAnimator.ofFloat(from, end);
            a.setDuration(800);
            a.setInterpolator(new DecelerateInterpolator(1.6f));
            a.addUpdateListener(v -> {
                shown = (float) v.getAnimatedValue();
                invalidate();
            });
            a.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight(), s = arc.getStrokeWidth() / 2f + 1f;
            r.set(s, s, w - s, h - s);
            canvas.drawOval(r, track);
            if (target >= 0f) {
                arc.setColor(target >= 50f ? PremiumUi.PROFIT : target >= 35f ? PremiumUi.WAIT : PremiumUi.LOSS);
                canvas.drawArc(r, -90f, 360f * Math.min(100f, shown) / 100f, false, arc);
                text.setColor(PremiumUi.TEXT);
                canvas.drawText(Math.round(shown) + "", w / 2f, h / 2f + text.getTextSize() * 0.36f, text);
            } else {
                text.setColor(PremiumUi.MUTED);
                canvas.drawText("—", w / 2f, h / 2f + text.getTextSize() * 0.36f, text);
            }
        }
    }

    /** Six result columns (전매 롱 / 기존 / 거울, 분할 롱 / 기존 / 거울): bar up for a profit, down for a loss, the whole-won number at its end. */
    static final class RuleColumns extends View {
        private double[] values = new double[6];
        private long[] counts = new long[6];
        private float[] shown = new float[6];
        private double scale = 1d;
        private int accent = Color.WHITE;
        private final Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint num = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint lab = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint base = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint best = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        RuleColumns(Context context) {
            super(context);
            float d = context.getResources().getDisplayMetrics().density;
            num.setTextAlign(Paint.Align.CENTER);
            num.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
            lab.setTextAlign(Paint.Align.CENTER);
            lab.setColor(PremiumUi.MUTED);
            base.setColor(Color.rgb(48, 58, 74));
            base.setStrokeWidth(1f * d);
            best.setStyle(Paint.Style.STROKE);
            best.setStrokeWidth(1.5f * d);
        }

        void set(double[] v, long[] n, float[] from, double scaleMax, int accentColor, boolean animate) {
            values = v;
            counts = n;
            scale = scaleMax <= 0 ? 1d : scaleMax;
            accent = accentColor;
            final float[] f = from.clone();
            final float[] t = new float[v.length];
            for (int i = 0; i < v.length; i++) t[i] = (float) v[i];
            shown = animate ? f.clone() : t.clone();
            invalidate();
            boolean moves = false;
            for (int i = 0; i < t.length; i++) if (Math.abs(t[i] - f[i]) > 0.5f) moves = true;
            if (!animate || !moves) {
                shown = t.clone();
                return;
            }
            ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
            a.setDuration(760);
            a.setInterpolator(new DecelerateInterpolator(1.6f));
            a.addUpdateListener(x -> {
                float p = (float) x.getAnimatedValue();
                for (int i = 0; i < shown.length; i++) shown[i] = f[i] + (t[i] - f[i]) * p;
                invalidate();
            });
            a.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            float d = getResources().getDisplayMetrics().density;
            float w = getWidth(), h = getHeight();
            float labelH = 30f * d, plotH = h - labelH, numH = 14f * d;
            float baseY = numH + (plotH - 2 * numH) / 2f;
            float maxBar = (plotH - 2 * numH) / 2f;
            float col = w / 6f;
            int bestIdx = -1;
            double bestVal = 0d;
            for (int i = 0; i < 6; i++) if (!RULE_REF[i] && counts[i] >= ShortBoardUi.MIN_SAMPLE && values[i] > bestVal) {
                bestVal = values[i];
                bestIdx = i;
            }
            canvas.drawLine(0, baseY, w, baseY, base);
            // divider between 전매 and 분할
            bar.setColor(Color.rgb(30, 38, 50));
            canvas.drawRect(w / 2f - 0.5f * d, 2 * d, w / 2f + 0.5f * d, h - 2 * d, bar);
            for (int i = 0; i < 6; i++) {
                float cx = col * i + col / 2f;
                if (i == bestIdx) {
                    best.setColor(accent);
                    r.set(col * i + 3 * d, 1f * d, col * (i + 1) - 3 * d, h - 1f * d);
                    canvas.drawRoundRect(r, 9 * d, 9 * d, best);
                }
                double v = shown[i];
                boolean empty = counts[i] == 0 && Math.abs(v) < 0.5d;
                float len = empty ? 0f : (float) Math.max(2 * d, Math.min(1d, Math.abs(v) / scale) * maxBar);
                float bw = Math.min(col * 0.46f, 22f * d);
                if (empty) {
                    bar.setColor(Color.rgb(40, 48, 62));
                    r.set(cx - bw / 2f, baseY - d, cx + bw / 2f, baseY + d);
                    canvas.drawRoundRect(r, d, d, bar);
                } else if (RULE_REF[i]) {
                    bar.setColor(Color.rgb(84, 94, 110));
                    if (v >= 0) r.set(cx - bw / 2f, baseY - len, cx + bw / 2f, baseY);
                    else r.set(cx - bw / 2f, baseY, cx + bw / 2f, baseY + len);
                    canvas.drawRoundRect(r, 3 * d, 3 * d, bar);
                } else if (v >= 0) {
                    bar.setColor(PremiumUi.PROFIT);
                    r.set(cx - bw / 2f, baseY - len, cx + bw / 2f, baseY);
                    canvas.drawRoundRect(r, 3 * d, 3 * d, bar);
                } else {
                    bar.setColor(PremiumUi.LOSS);
                    r.set(cx - bw / 2f, baseY, cx + bw / 2f, baseY + len);
                    canvas.drawRoundRect(r, 3 * d, 3 * d, bar);
                }
                // number at the end of the bar, shrunk to the column width
                String text = empty ? "—" : signed(v) + "원";
                float size = 11f * d;
                num.setTextSize(size);
                while (num.measureText(text) > col - 4 * d && size > 7f * d) {
                    size -= 0.5f * d;
                    num.setTextSize(size);
                }
                num.setColor(empty || RULE_REF[i] ? Color.rgb(120, 132, 150) : v >= 0 ? PremiumUi.PROFIT : PremiumUi.LOSS);
                float ty = v >= 0 || empty ? baseY - len - 3 * d : baseY + len + num.getTextSize() + 1 * d;
                if (empty) ty = baseY - 5 * d;
                canvas.drawText(text, cx, ty, num);
                // label
                lab.setTextSize(10f * d);
                lab.setColor(i == bestIdx ? PremiumUi.TEXT : RULE_REF[i] ? Color.rgb(110, 122, 140) : PremiumUi.MUTED);
                canvas.drawText(RULE_TOP[i], cx, h - 16f * d, lab);
                canvas.drawText(RULE_BOTTOM[i], cx, h - 4f * d, lab);
            }
        }
    }
}
