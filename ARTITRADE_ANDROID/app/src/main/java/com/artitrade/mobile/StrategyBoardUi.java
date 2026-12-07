package com.artitrade.mobile;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.Build;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.PathInterpolator;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 1.2.4 (#249): the home page of one strategy as a compact board: the result (glides) with the confirmed / held pills and the win-rate ring, four count
 * chips that open the lists (held / waiting / bought / sold, each a small circle glyph and a number), the time-frame chips (result + bar on one scale),
 * and for the chosen scope the result curve (draws itself). It replaces the stack of foldable time-frame cards. Presentation only: the numbers are the
 * Stats the old cards used; nothing is written. Motion (rise-in once per visit, values gliding from the last shown value, ring / bar / curve growing) is
 * skipped when the system animation scale is 0.
 */
final class StrategyBoardUi {
    interface Host {
        void go(String page);
        void remember(String scopeKey);
    }

    static final class Scope {
        String key = "all", label = "전체";
        double total = Double.NaN, realized = Double.NaN, unrealized = Double.NaN, win = Double.NaN;
        int holding = 0, pending = 0, bought = 0, sold = 0;
        double[] series = new double[0];
    }

    private static final int WIN_BAR_DP = 72;                     // 1.4.2 (owner): the win-rate bar is half of its old length

    private final Context c;
    private final Map<String, Float> memory;
    private final Host host;
    private final boolean animate;
    private boolean entrance;
    private boolean tapped;
    private final float density;
    private final int accent;
    private final ArrayList<Scope> scopes;
    private final LinearLayout root;
    private final LinearLayout detail;
    private String sel;
    private int riseIndex = 0;
    private final String id;
    private final List<StrategyInsights.Item> insights;

    StrategyBoardUi(Context context, String id, int accent, ArrayList<Scope> scopes, String selected, Map<String, Float> memory, Host host,
                    List<StrategyInsights.Item> insights) {
        this.c = context;
        this.insights = insights == null ? new ArrayList<StrategyInsights.Item>() : insights;
        this.id = id;
        this.accent = accent;
        this.scopes = scopes;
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
        this.sel = "all";
        for (Scope s : scopes) if (s.key.equals(selected)) this.sel = s.key;
        root = new LinearLayout(context);
        root.setOrientation(LinearLayout.VERTICAL);
        detail = new LinearLayout(context);
        detail.setOrientation(LinearLayout.VERTICAL);
        build();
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

    private static int tone(double v) {
        return Double.isNaN(v) ? PremiumUi.MUTED : v > 0 ? PremiumUi.PROFIT : v < 0 ? PremiumUi.LOSS : PremiumUi.TEXT;
    }

    private void glide(final TextView t, final String key, final double to, final String suffix, final boolean plain) {
        Float last = memory.get(key);
        final double from = last == null ? 0d : last;
        memory.put(key, (float) to);
        t.setText((plain ? String.valueOf(Math.round(to)) : signed(to)) + suffix);
        if (!animate || Math.abs(from - to) < 0.5d) return;
        ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
        a.setDuration(650);
        a.setInterpolator(new DecelerateInterpolator(1.6f));
        a.addUpdateListener(v -> {
            double now = from + (to - from) * (float) v.getAnimatedValue();
            t.setText((plain ? String.valueOf(Math.round(now)) : signed(now)) + suffix);
        });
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
        v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setStartDelay(Math.min(index, 10) * 55L).setDuration(460)
            .setInterpolator(new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)).start();
    }

    private Scope scope(String key) {
        for (Scope s : scopes) if (s.key.equals(key)) return s;
        return scopes.get(0);
    }

    // ------------------------------------------------------------------ build
    private void build() {
        Scope all = scope("all");
        // hero (1.4.2, owner): result left (win-rate bar half as long as before), 확정 / 보유 bars on the right about twice as long
        LinearLayout hero = new LinearLayout(c);
        hero.setGravity(Gravity.CENTER_VERTICAL);
        hero.setPadding(dp(14), dp(9), dp(12), dp(9));
        hero.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 16));
        LinearLayout left = new LinearLayout(c);
        left.setOrientation(LinearLayout.VERTICAL);
        boolean known = !Double.isNaN(all.total);
        TextView total = tv(known ? "0" : "—", 24, tone(all.total), true);
        total.setSingleLine(true);
        if (Build.VERSION.SDK_INT >= 26) total.setAutoSizeTextTypeUniformWithConfiguration(14, 24, 1, TypedValue.COMPLEX_UNIT_SP);
        if (known) glide(total, id + "|total", all.total, "원", false);
        left.addView(total, new LinearLayout.LayoutParams(-1, dp(34)));
        IntegratedBoardUi.WinBar winBar = new IntegratedBoardUi.WinBar(c);
        winBar.set(Double.isNaN(all.win) ? -1f : (float) all.win, accent);
        LinearLayout.LayoutParams wb = new LinearLayout.LayoutParams(dp(WIN_BAR_DP), dp(4));
        wb.setMargins(0, dp(2), dp(10), dp(3));
        left.addView(winBar, wb);
        TextView winText = tv((Double.isNaN(all.win) ? "승률 —" : "승률 " + Math.round(all.win) + "%") + " · " + all.sold + "건", 10, PremiumUi.MUTED, false);
        winText.setSingleLine(true);
        left.addView(winText, new LinearLayout.LayoutParams(-1, dp(14)));
        hero.addView(left, new LinearLayout.LayoutParams(0, -2, 0.36f));
        double heroMax = 10000d;
        if (!Double.isNaN(all.realized)) heroMax = Math.max(heroMax, Math.abs(all.realized));
        if (!Double.isNaN(all.unrealized)) heroMax = Math.max(heroMax, Math.abs(all.unrealized));
        LinearLayout right = new LinearLayout(c);
        right.setOrientation(LinearLayout.VERTICAL);
        right.addView(amountLine("확정", all.realized, id + "|realized", heroMax), new LinearLayout.LayoutParams(-1, dp(24)));
        LinearLayout.LayoutParams hl2 = new LinearLayout.LayoutParams(-1, dp(24));
        hl2.setMargins(0, dp(3), 0, 0);
        right.addView(amountLine("보유", all.unrealized, id + "|unrealized", heroMax), hl2);
        hero.addView(right, new LinearLayout.LayoutParams(0, -2, 0.64f));
        LinearLayout.LayoutParams hl = new LinearLayout.LayoutParams(-1, -2);
        hl.setMargins(0, dp(2), 0, dp(4));
        root.addView(hero, hl);
        rise(hero);

        // the curve of the chosen scope directly under the result card (1.4.2, owner)
        LinearLayout.LayoutParams dl = new LinearLayout.LayoutParams(-1, -2);
        dl.setMargins(0, 0, 0, dp(5));
        root.addView(detail, dl);
        fillDetail(tapped);
        rise(detail);

        // counts of the chosen scope: one slim strip (a different, smaller shape than the result tiles below, which matter more)
        Scope cur = scope(sel);
        LinearLayout strip = new LinearLayout(c);
        strip.setGravity(Gravity.CENTER_VERTICAL);
        strip.setBackground(PremiumUi.rounded(c, Color.rgb(11, 15, 21), PremiumUi.LINE, 15));
        strip.addView(countCell("보유", cur.holding, "positions", PremiumUi.PROFIT, 0), new LinearLayout.LayoutParams(0, -1, 1f));
        strip.addView(divider(), new LinearLayout.LayoutParams(Math.max(1, dp(1)), dp(14)));
        strip.addView(countCell("대기", cur.pending, "pending", PremiumUi.WAIT, 1), new LinearLayout.LayoutParams(0, -1, 1f));
        strip.addView(divider(), new LinearLayout.LayoutParams(Math.max(1, dp(1)), dp(14)));
        strip.addView(countCell("매수", cur.bought, "executions", accent, 2), new LinearLayout.LayoutParams(0, -1, 1f));
        strip.addView(divider(), new LinearLayout.LayoutParams(Math.max(1, dp(1)), dp(14)));
        strip.addView(countCell("매도", cur.sold, "executions", Color.rgb(176, 150, 255), 3), new LinearLayout.LayoutParams(0, -1, 1f));
        LinearLayout.LayoutParams cl = new LinearLayout.LayoutParams(-1, dp(30));
        cl.setMargins(0, 0, 0, dp(6));
        root.addView(strip, cl);
        rise(strip);

        // time-frame result tiles: the result is the important number, so these are the large ones (result, 확정 / 보유 in short, bar on one scale)
        if (scopes.size() > 1) {
            double barMax = 10000d;                                              // won; one scale for every 확정 / 보유 bar of the row
            for (Scope s : scopes) {
                if (!Double.isNaN(s.realized)) barMax = Math.max(barMax, Math.abs(s.realized));
                if (!Double.isNaN(s.unrealized)) barMax = Math.max(barMax, Math.abs(s.unrealized));
            }
            LinearLayout row = new LinearLayout(c);
            for (int i = 0; i < scopes.size(); i++) {
                Scope s = scopes.get(i);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1f);
                if (i > 0) lp.setMargins(dp(4), 0, 0, 0);
                row.addView(frameChip(s, barMax), lp);
            }
            LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(-1, -2);
            rl.setMargins(0, 0, 0, dp(6));
            root.addView(row, rl);
            rise(row);
        }
        if (!insights.isEmpty()) addInsights();
    }

    /** The three things to know about this strategy, one shape per line (filled bottom of the page, owner 2026-12-07). */
    private void addInsights() {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(12), dp(8), dp(12), dp(6));
        box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 14));
        LinearLayout head = new LinearLayout(c);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = tv("꼭 알아야 할 3가지", 13, PremiumUi.TEXT, true);
        title.setSingleLine(true);
        head.addView(title, new LinearLayout.LayoutParams(0, dp(22), 1f));
        head.addView(tv(StrategyInsights.AS_OF, 10, PremiumUi.MUTED, false), new LinearLayout.LayoutParams(-2, dp(22)));
        box.addView(head, new LinearLayout.LayoutParams(-1, dp(22)));
        for (int i = 0; i < insights.size(); i++) {
            StrategyInsights.Item it = insights.get(i);
            View rule = new View(c);
            rule.setBackgroundColor(PremiumUi.LINE);
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, Math.max(1, dp(1)));
            rp.setMargins(0, dp(5), 0, 0);
            box.addView(rule, rp);
            LinearLayout line = new LinearLayout(c);
            line.setGravity(Gravity.CENTER_VERTICAL);
            line.setPadding(0, dp(6), 0, dp(6));
            StrategyInsights.Glyph glyph = new StrategyInsights.Glyph(c, it.kind);
            line.addView(glyph, new LinearLayout.LayoutParams(dp(26), dp(26)));
            LinearLayout text = new LinearLayout(c);
            text.setOrientation(LinearLayout.VERTICAL);
            TextView h = tv(it.head, 10, PremiumUi.MUTED, false);                      // small title of the line
            h.setSingleLine(true);
            text.addView(h, new LinearLayout.LayoutParams(-1, dp(14)));
            TextView d = tv(it.detail, 13, PremiumUi.TEXT, true);                      // ONE line, shrinks instead of wrapping
            d.setSingleLine(true);
            if (Build.VERSION.SDK_INT >= 26) d.setAutoSizeTextTypeUniformWithConfiguration(9, 13, 1, TypedValue.COMPLEX_UNIT_SP);
            text.addView(d, new LinearLayout.LayoutParams(-1, dp(20)));
            LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(0, -2, 1f);
            tp.setMargins(dp(10), 0, 0, 0);
            line.addView(text, tp);
            line.setContentDescription(it.head + ". " + it.detail);
            box.addView(line, new LinearLayout.LayoutParams(-1, -2));
            if (animate && entrance) {
                line.setAlpha(0f);
                line.animate().alpha(1f).setStartDelay(260L + i * 110L).setDuration(420).setInterpolator(new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)).start();
            }
        }
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-1, -2);
        bp.setMargins(0, 0, 0, dp(6));
        root.addView(box, bp);
        rise(box);
    }

    private View divider() {
        View v = new View(c);
        v.setBackgroundColor(PremiumUi.LINE);
        return v;
    }

    /** label + diverging bar + the amount in won (the amount is written even when the bar is too short to see). */
    private View amountLine(String label, double v, String key, double scale) {
        boolean known = !Double.isNaN(v);
        LinearLayout l = new LinearLayout(c);
        l.setGravity(Gravity.CENTER_VERTICAL);
        l.addView(tv(label, 10, PremiumUi.MUTED, false), new LinearLayout.LayoutParams(dp(24), -1));
        IntegratedBoardUi.Bar bar = new IntegratedBoardUi.Bar(c);
        float target = known ? (float) Math.max(-1d, Math.min(1d, v / scale)) : 0f;
        Float last = memory.get(key + "|bar");
        bar.set(last == null ? 0f : last, target, animate);
        memory.put(key + "|bar", target);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, dp(6), 1f);
        bp.setMargins(dp(2), 0, dp(6), 0);
        l.addView(bar, bp);
        TextView amount = tv("—", 13, tone(v), true);
        amount.setSingleLine(true);
        amount.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        if (Build.VERSION.SDK_INT >= 26) amount.setAutoSizeTextTypeUniformWithConfiguration(9, 13, 1, TypedValue.COMPLEX_UNIT_SP);
        if (known) glide(amount, key, v, "원", false);
        l.addView(amount, new LinearLayout.LayoutParams(dp(80), -1));
        return l;
    }

    /** One cell of the slim count strip: a tiny glyph, the label and the number (a list shortcut, small on purpose). */
    private View countCell(String label, int value, final String page, int color, int index) {
        LinearLayout cell = new LinearLayout(c);
        cell.setGravity(Gravity.CENTER);
        cell.setClickable(true);
        cell.setOnClickListener(v -> host.go(page));
        PremiumUi.tapMotion(cell);
        Glyph g = new Glyph(c, index, color);
        cell.addView(g, new LinearLayout.LayoutParams(dp(13), dp(13)));
        TextView l = tv(label, 10, PremiumUi.MUTED, false);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -1);
        lp.setMargins(dp(4), 0, dp(3), 0);
        cell.addView(l, lp);
        TextView n = tv("0", 13, PremiumUi.TEXT, true);
        n.setSingleLine(true);
        glide(n, id + "|chip|" + label + "|" + sel, value, "", true);
        cell.addView(n, new LinearLayout.LayoutParams(-2, -1));
        cell.setContentDescription(label + " " + value + "건");
        return cell;
    }

    private View frameChip(final Scope s, double barMax) {
        boolean on = s.key.equals(sel);
        LinearLayout chip = new LinearLayout(c);
        chip.setOrientation(LinearLayout.VERTICAL);
        chip.setGravity(Gravity.CENTER_HORIZONTAL);
        chip.setPadding(dp(6), dp(9), dp(6), dp(10));
        chip.setBackground(PremiumUi.rounded(c, on ? Color.rgb(25, 38, 54) : PremiumUi.SURFACE, on ? Color.rgb(112, 166, 255) : PremiumUi.LINE, 13));
        chip.setClickable(true);
        chip.setOnClickListener(v -> choose(s.key));
        PremiumUi.tapMotion(chip);
        TextView l1 = tv(s.label, 12, on ? PremiumUi.TEXT : PremiumUi.MUTED, true);
        l1.setGravity(Gravity.CENTER);
        chip.addView(l1, new LinearLayout.LayoutParams(-1, dp(16)));
        boolean known = !Double.isNaN(s.total);
        String amountText = known ? signed(s.total) + "원" : "—";
        TextView l2 = tv(amountText, 18, tone(s.total), true);                              // the result in won: the biggest figure of the tile
        l2.setGravity(Gravity.CENTER);
        l2.setSingleLine(true);
        if (Build.VERSION.SDK_INT >= 26) l2.setAutoSizeTextTypeUniformWithConfiguration(8, 18, 1, TypedValue.COMPLEX_UNIT_SP);
        chip.addView(l2, new LinearLayout.LayoutParams(-1, dp(26)));
        LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(-1, dp(14));
        rl.setMargins(0, dp(6), 0, 0);
        chip.addView(splitBar("확", s.realized, id + "|fr|" + s.key, barMax), rl);
        LinearLayout.LayoutParams hl = new LinearLayout.LayoutParams(-1, dp(14));
        hl.setMargins(0, dp(3), 0, 0);
        chip.addView(splitBar("보", s.unrealized, id + "|fh|" + s.key, barMax), hl);
        chip.setContentDescription(s.label + " 누적 " + amountText + " · 확정 " + (Double.isNaN(s.realized) ? "—" : signed(s.realized) + "원")
            + " · 보유 " + (Double.isNaN(s.unrealized) ? "—" : signed(s.unrealized) + "원"));
        return chip;
    }

    /** One letter and a thick diverging bar (profit to the right, loss to the left) on the row's common scale: a shape instead of a number. */
    private View splitBar(String letter, double v, String key, double scale) {
        boolean known = !Double.isNaN(v);
        LinearLayout l = new LinearLayout(c);
        l.setGravity(Gravity.CENTER_VERTICAL);
        TextView t = tv(letter, 9, PremiumUi.MUTED, false);
        t.setGravity(Gravity.CENTER);
        l.addView(t, new LinearLayout.LayoutParams(dp(12), -1));
        IntegratedBoardUi.Bar bar = new IntegratedBoardUi.Bar(c);
        float target = known ? (float) Math.max(-1d, Math.min(1d, v / scale)) : 0f;
        Float last = memory.get(key);
        bar.set(last == null ? 0f : last, target, animate);
        memory.put(key, target);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, dp(9), 1f);
        bp.setMargins(dp(2), 0, 0, 0);
        l.addView(bar, bp);
        return l;
    }

    private void choose(String key) {
        if (key.equals(sel)) return;
        sel = key;
        host.remember(key);
        build2();
    }

    /** Re-draws the chips highlight and the detail without rebuilding the whole page. */
    private void build2() {
        root.removeAllViews();
        entrance = false;                                                        // no entrance replay on a tap
        tapped = true;
        riseIndex = 0;
        build();
    }

    // ------------------------------------------------------------------ detail
    /** The compact curve card of the chosen scope (title, 확정, 승률 on one line; the curve below it). */
    private void fillDetail(boolean fade) {
        detail.removeAllViews();
        Scope s = scope(sel);
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(12), dp(6), dp(12), dp(6));
        box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 14));
        LinearLayout top = new LinearLayout(c);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = tv(s.label + " 실현손익 추세", 12, PremiumUi.MUTED, true);
        title.setSingleLine(true);
        top.addView(title, new LinearLayout.LayoutParams(0, dp(20), 1f));
        if (!Double.isNaN(s.win)) {
            TextView w = tv("승률 " + Math.round(s.win) + "%", 11, PremiumUi.MUTED, false);
            top.addView(w, new LinearLayout.LayoutParams(-2, dp(20)));
        }
        box.addView(top, new LinearLayout.LayoutParams(-1, dp(20)));
        LinearLayout pills = new LinearLayout(c);                                           // exact 확정 / 보유 of the chosen scope (the tiles show them as bars)
        pills.addView(pnlPill("확정", s.realized), new LinearLayout.LayoutParams(0, dp(22), 1f));
        pills.addView(pnlPill("보유", s.unrealized), new LinearLayout.LayoutParams(0, dp(22), 1f));
        LinearLayout.LayoutParams pl = new LinearLayout.LayoutParams(-1, dp(22));
        pl.setMargins(0, dp(2), 0, 0);
        box.addView(pills, pl);
        if (s.series.length >= 2) {
            ShortBoardUi.SparkView spark = new ShortBoardUi.SparkView(c);
            String memKey = id + "|spark|" + s.key + "|" + s.series.length;
            boolean fresh = !memory.containsKey(memKey);
            memory.put(memKey, 1f);
            spark.set(s.series, animate && (fresh || fade));
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, dp(64));
            sp.setMargins(0, dp(2), 0, 0);
            box.addView(spark, sp);
        } else {
            TextView none = tv("체결이 쌓이면 곡선이 그려집니다", 12, PremiumUi.MUTED, false);
            none.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams np = new LinearLayout.LayoutParams(-1, dp(34));
            np.setMargins(0, dp(2), 0, 0);
            box.addView(none, np);
        }
        detail.addView(box, new LinearLayout.LayoutParams(-1, -2));
        if (fade && animate) {
            box.setAlpha(0f);
            box.setTranslationY(dp(6));
            box.animate().alpha(1f).translationY(0f).setDuration(320).setInterpolator(new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)).start();
        }
    }

    private View pnlPill(String label, double v) {
        boolean known = !Double.isNaN(v);
        LinearLayout p = new LinearLayout(c);
        p.setGravity(Gravity.CENTER_VERTICAL);
        View dot = new View(c);
        dot.setBackground(PremiumUi.rounded(c, tone(v), Color.TRANSPARENT, 4));
        p.addView(dot, new LinearLayout.LayoutParams(dp(8), dp(8)));
        LinearLayout.LayoutParams ll = new LinearLayout.LayoutParams(-2, -1);
        ll.setMargins(dp(6), 0, dp(6), 0);
        p.addView(tv(label, 11, PremiumUi.MUTED, false), ll);
        TextView n = tv(known ? signed(v) + "원" : "—", 13, tone(v), true);
        n.setSingleLine(true);
        p.addView(n, new LinearLayout.LayoutParams(-2, -1));
        return p;
    }

    // ------------------------------------------------------------------ glyphs
    /** Small circle glyph of a count chip: held = ring with dot, waiting = clock hands, bought = arrow in, sold = arrow out. */
    static final class Glyph extends View {
        private final int kind;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        Glyph(Context context, int kind, int color) {
            super(context);
            this.kind = kind;
            p.setColor(color);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeWidth(1.5f * context.getResources().getDisplayMetrics().density);
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight(), cx = w / 2f, cy = h / 2f, rad = Math.min(w, h) / 2f - p.getStrokeWidth();
            r.set(cx - rad, cy - rad, cx + rad, cy + rad);
            canvas.drawOval(r, p);
            switch (kind) {
                case 0:                                                           // held: filled centre
                    p.setStyle(Paint.Style.FILL);
                    canvas.drawCircle(cx, cy, rad * 0.38f, p);
                    p.setStyle(Paint.Style.STROKE);
                    break;
                case 1:                                                           // waiting: clock hands
                    canvas.drawLine(cx, cy, cx, cy - rad * 0.6f, p);
                    canvas.drawLine(cx, cy, cx + rad * 0.45f, cy, p);
                    break;
                case 2:                                                           // bought: arrow pointing in (down)
                    canvas.drawLine(cx, cy - rad * 0.5f, cx, cy + rad * 0.45f, p);
                    canvas.drawLine(cx - rad * 0.4f, cy + rad * 0.05f, cx, cy + rad * 0.45f, p);
                    canvas.drawLine(cx + rad * 0.4f, cy + rad * 0.05f, cx, cy + rad * 0.45f, p);
                    break;
                default:                                                          // sold: arrow pointing out (up)
                    canvas.drawLine(cx, cy + rad * 0.5f, cx, cy - rad * 0.45f, p);
                    canvas.drawLine(cx - rad * 0.4f, cy - rad * 0.05f, cx, cy - rad * 0.45f, p);
                    canvas.drawLine(cx + rad * 0.4f, cy - rad * 0.05f, cx, cy - rad * 0.45f, p);
                    break;
            }
        }
    }
}
