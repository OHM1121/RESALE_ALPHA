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
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.NumberFormat;
import java.util.ArrayList;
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

    StrategyBoardUi(Context context, String id, int accent, ArrayList<Scope> scopes, String selected, Map<String, Float> memory, Host host) {
        this.c = context;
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

    private void rise(View v) {
        int index = riseIndex++;
        if (!animate || !entrance) return;
        v.setAlpha(0f);
        v.setTranslationY(dp(12));
        v.animate().alpha(1f).translationY(0f).setStartDelay(Math.min(index, 10) * 45L).setDuration(380)
            .setInterpolator(new DecelerateInterpolator(1.8f)).start();
    }

    private Scope scope(String key) {
        for (Scope s : scopes) if (s.key.equals(key)) return s;
        return scopes.get(0);
    }

    // ------------------------------------------------------------------ build
    private void build() {
        Scope all = scope("all");
        // hero (1.3.2, R25, owner sketch): total on the left with the win-rate bar under it, 확정 / 보유 bars with won amounts on the right
        LinearLayout hero = new LinearLayout(c);
        hero.setGravity(Gravity.CENTER_VERTICAL);
        hero.setPadding(dp(14), dp(9), dp(12), dp(9));
        hero.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 16));
        LinearLayout left = new LinearLayout(c);
        left.setOrientation(LinearLayout.VERTICAL);
        boolean known = !Double.isNaN(all.total);
        TextView total = tv(known ? "0" : "—", 26, tone(all.total), true);
        total.setSingleLine(true);
        if (known) glide(total, id + "|total", all.total, "원", false);
        left.addView(total, new LinearLayout.LayoutParams(-1, dp(34)));
        IntegratedBoardUi.WinBar winBar = new IntegratedBoardUi.WinBar(c);
        winBar.set(Double.isNaN(all.win) ? -1f : (float) all.win, accent);
        LinearLayout.LayoutParams wb = new LinearLayout.LayoutParams(-1, dp(4));
        wb.setMargins(0, dp(2), dp(10), dp(3));
        left.addView(winBar, wb);
        TextView winText = tv((Double.isNaN(all.win) ? "승률 —" : "승률 " + Math.round(all.win) + "%") + " · 청산 " + all.sold + "건", 10, PremiumUi.MUTED, false);
        winText.setSingleLine(true);
        left.addView(winText, new LinearLayout.LayoutParams(-1, dp(14)));
        hero.addView(left, new LinearLayout.LayoutParams(0, -2, 0.95f));
        double heroMax = 10000d;
        if (!Double.isNaN(all.realized)) heroMax = Math.max(heroMax, Math.abs(all.realized));
        if (!Double.isNaN(all.unrealized)) heroMax = Math.max(heroMax, Math.abs(all.unrealized));
        LinearLayout right = new LinearLayout(c);
        right.setOrientation(LinearLayout.VERTICAL);
        right.addView(amountLine("확정", all.realized, id + "|realized", heroMax), new LinearLayout.LayoutParams(-1, dp(24)));
        LinearLayout.LayoutParams hl2 = new LinearLayout.LayoutParams(-1, dp(24));
        hl2.setMargins(0, dp(3), 0, 0);
        right.addView(amountLine("보유", all.unrealized, id + "|unrealized", heroMax), hl2);
        hero.addView(right, new LinearLayout.LayoutParams(0, -2, 1.05f));
        LinearLayout.LayoutParams hl = new LinearLayout.LayoutParams(-1, -2);
        hl.setMargins(0, dp(2), 0, dp(4));
        root.addView(hero, hl);
        rise(hero);

        // count chips
        LinearLayout chips = new LinearLayout(c);
        chips.addView(countChip("보유", all.holding, "positions", PremiumUi.PROFIT, 0), new LinearLayout.LayoutParams(0, dp(42), 1f));
        chips.addView(countChip("대기", all.pending, "pending", PremiumUi.WAIT, 1), chipParams());
        chips.addView(countChip("매수", all.bought, "executions", accent, 2), chipParams());
        chips.addView(countChip("매도", all.sold, "executions", Color.rgb(176, 150, 255), 3), chipParams());
        LinearLayout.LayoutParams cl = new LinearLayout.LayoutParams(-1, dp(42));
        cl.setMargins(0, 0, 0, dp(4));
        root.addView(chips, cl);
        rise(chips);

        // time-frame chips
        if (scopes.size() > 1) {
            double maxAbs = 1d;
            for (Scope s : scopes) if (!"all".equals(s.key) && !Double.isNaN(s.total)) maxAbs = Math.max(maxAbs, Math.abs(s.total));
            LinearLayout row = new LinearLayout(c);
            for (int i = 0; i < scopes.size(); i++) {
                Scope s = scopes.get(i);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1f);
                if (i > 0) lp.setMargins(dp(4), 0, 0, 0);
                row.addView(frameChip(s, maxAbs), lp);
            }
            root.addView(row, new LinearLayout.LayoutParams(-1, -2));
            rise(row);
        }
        LinearLayout.LayoutParams dl = new LinearLayout.LayoutParams(-1, -2);
        dl.setMargins(0, dp(4), 0, dp(4));
        root.addView(detail, dl);
        fillDetail(tapped);
        rise(detail);
    }

    private LinearLayout.LayoutParams chipParams() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(42), 1f);
        p.setMargins(dp(5), 0, 0, 0);
        return p;
    }

    /** label + diverging bar + the amount in won (the amount is written even when the bar is too short to see). */
    private View amountLine(String label, double v, String key, double scale) {
        boolean known = !Double.isNaN(v);
        LinearLayout l = new LinearLayout(c);
        l.setGravity(Gravity.CENTER_VERTICAL);
        l.addView(tv(label, 10, PremiumUi.MUTED, false), new LinearLayout.LayoutParams(dp(26), -1));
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
        if (known) glide(amount, key, v, "원", false);
        l.addView(amount, new LinearLayout.LayoutParams(dp(88), -1));
        return l;
    }

    private View countChip(String label, int value, final String page, int color, int index) {
        LinearLayout chip = new LinearLayout(c);
        chip.setGravity(Gravity.CENTER_VERTICAL);
        chip.setPadding(dp(9), 0, dp(8), 0);
        chip.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 13));
        chip.setClickable(true);
        chip.setOnClickListener(v -> host.go(page));
        PremiumUi.tapMotion(chip);
        Glyph g = new Glyph(c, index, color);
        chip.addView(g, new LinearLayout.LayoutParams(dp(18), dp(18)));
        LinearLayout col = new LinearLayout(c);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView n = tv("0", 16, PremiumUi.TEXT, true);
        n.setSingleLine(true);
        glide(n, id + "|chip|" + label, value, "건", true);
        col.addView(n, new LinearLayout.LayoutParams(-1, dp(20)));
        TextView l = tv(label, 10, PremiumUi.MUTED, false);
        col.addView(l, new LinearLayout.LayoutParams(-1, dp(12)));
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(0, -2, 1f);
        cp.setMargins(dp(8), 0, 0, 0);
        chip.addView(col, cp);
        return chip;
    }

    private View frameChip(final Scope s, double maxAbs) {
        boolean on = s.key.equals(sel);
        LinearLayout chip = new LinearLayout(c);
        chip.setOrientation(LinearLayout.VERTICAL);
        chip.setGravity(Gravity.CENTER);
        chip.setPadding(dp(2), dp(5), dp(2), dp(5));
        chip.setBackground(PremiumUi.rounded(c, on ? Color.rgb(25, 38, 54) : PremiumUi.SURFACE, on ? Color.rgb(112, 166, 255) : PremiumUi.LINE, 11));
        chip.setClickable(true);
        chip.setOnClickListener(v -> choose(s.key));
        PremiumUi.tapMotion(chip);
        TextView l1 = tv(s.label, 11, on ? PremiumUi.TEXT : PremiumUi.MUTED, true);
        l1.setGravity(Gravity.CENTER);
        chip.addView(l1, new LinearLayout.LayoutParams(-1, dp(15)));
        boolean known = !Double.isNaN(s.total);
        String amountText = known ? signed(s.total) + "원" : "—";
        TextView l2 = tv(amountText, amountText.length() > 9 ? 9 : 11, tone(s.total), true);
        l2.setGravity(Gravity.CENTER);
        l2.setSingleLine(true);
        chip.addView(l2, new LinearLayout.LayoutParams(-1, dp(15)));
        if (!"all".equals(s.key)) {
            IntegratedBoardUi.Bar bar = new IntegratedBoardUi.Bar(c);
            double target = known ? Math.max(-1d, Math.min(1d, s.total / maxAbs)) : 0d;
            Float last = memory.get(id + "|fbar|" + s.key);
            bar.set(last == null ? 0f : last, (float) target, animate);
            memory.put(id + "|fbar|" + s.key, (float) target);
            LinearLayout.LayoutParams bl = new LinearLayout.LayoutParams(-1, dp(4));
            bl.setMargins(dp(6), dp(4), dp(6), 0);
            chip.addView(bar, bl);
        }
        return chip;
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
    private void fillDetail(boolean fade) {
        detail.removeAllViews();
        Scope s = scope(sel);
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(12), dp(8), dp(12), dp(8));
        box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 14));
        LinearLayout top = new LinearLayout(c);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = tv(s.label + " 실현손익 추세", 13, PremiumUi.TEXT, true);
        top.addView(title, new LinearLayout.LayoutParams(0, dp(22), 1f));
        boolean known = !Double.isNaN(s.realized);
        TextView r = tv(known ? "확정 " + signed(s.realized) + "원" : "—", 13, tone(s.realized), true);
        r.setSingleLine(true);
        top.addView(r, new LinearLayout.LayoutParams(-2, dp(22)));
        if (!Double.isNaN(s.win)) {
            TextView w = tv("  승률 " + Math.round(s.win) + "%", 12, PremiumUi.MUTED, false);
            top.addView(w, new LinearLayout.LayoutParams(-2, dp(22)));
        }
        box.addView(top, new LinearLayout.LayoutParams(-1, dp(22)));
        if (s.series.length >= 2) {
            ShortBoardUi.SparkView spark = new ShortBoardUi.SparkView(c);
            String memKey = id + "|spark|" + s.key + "|" + s.series.length;
            boolean fresh = !memory.containsKey(memKey);
            memory.put(memKey, 1f);
            spark.set(s.series, animate && fresh);
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, dp(80));
            sp.setMargins(0, dp(4), 0, 0);
            box.addView(spark, sp);
        } else {
            TextView none = tv("체결이 쌓이면 곡선이 그려집니다", 12, PremiumUi.MUTED, false);
            none.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams np = new LinearLayout.LayoutParams(-1, dp(36));
            np.setMargins(0, dp(2), 0, 0);
            box.addView(none, np);
        }
        // the scope's own counts as small circles
        LinearLayout nums = new LinearLayout(c);
        nums.setGravity(Gravity.CENTER_VERTICAL);
        String[] names = {"보유", "대기", "매수", "매도"};
        int[] values = {s.holding, s.pending, s.bought, s.sold};
        int[] colors = {PremiumUi.PROFIT, PremiumUi.WAIT, accent, Color.rgb(176, 150, 255)};
        for (int i = 0; i < 4; i++) {
            LinearLayout cell = new LinearLayout(c);
            cell.setGravity(Gravity.CENTER);
            View dot = new View(c);
            dot.setBackground(PremiumUi.rounded(c, colors[i], Color.TRANSPARENT, 4));
            cell.addView(dot, new LinearLayout.LayoutParams(dp(7), dp(7)));
            TextView t = tv(names[i] + " " + values[i] + "건", 12, PremiumUi.TEXT, false);
            LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(-2, -2);
            tp.setMargins(dp(5), 0, 0, 0);
            cell.addView(t, tp);
            nums.addView(cell, new LinearLayout.LayoutParams(0, dp(22), 1f));
        }
        LinearLayout.LayoutParams nl = new LinearLayout.LayoutParams(-1, dp(22));
        nl.setMargins(0, dp(4), 0, 0);
        box.addView(nums, nl);
        detail.addView(box, new LinearLayout.LayoutParams(-1, -2));
        if (fade && animate) {
            box.setAlpha(0f);
            box.animate().alpha(1f).setDuration(260).start();
        }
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
            p.setStrokeWidth(2f * context.getResources().getDisplayMetrics().density);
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
