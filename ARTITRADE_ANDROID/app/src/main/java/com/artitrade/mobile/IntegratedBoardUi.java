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
    }

    static final class Tile {
        String market = "", strategy = "", title = "";
        double total = Double.NaN, realized = Double.NaN, unrealized = Double.NaN, win = Double.NaN;
        int closed = 0, held = 0;
        boolean error = false;
        JSONObject ruleSummary;                                  // short strategies only
    }

    static final class Group {
        String title = "";
        int accent = Color.WHITE;
        final ArrayList<Tile> tiles = new ArrayList<>();
    }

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

    IntegratedBoardUi(Context context, double total, double realized, double unrealized, boolean complete, String incompleteText, ArrayList<Group> groups,
                      Map<String, Float> memory, Host host) {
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
        hero(total, realized, unrealized, complete, incompleteText);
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

    private void rise(View v) {
        int index = riseIndex++;
        if (!animate || !entrance) return;
        v.setAlpha(0f);
        v.setTranslationY(dp(12));
        v.animate().alpha(1f).translationY(0f).setStartDelay(Math.min(index, 14) * 40L).setDuration(380)
            .setInterpolator(new DecelerateInterpolator(1.8f)).start();
    }

    // ------------------------------------------------------------------ hero
    private void hero(double total, double realized, double unrealized, boolean complete, String incompleteText) {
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
        p.setPadding(dp(11), 0, dp(11), 0);
        p.setBackground(PremiumUi.rounded(c, (color & 0x00FFFFFF) | 0x1C000000, (color & 0x00FFFFFF) | 0x4D000000, 15));
        View dot = new View(c);
        dot.setBackground(PremiumUi.rounded(c, color, Color.TRANSPARENT, 4));
        p.addView(dot, new LinearLayout.LayoutParams(dp(8), dp(8)));
        TextView l = tv(label, 12, PremiumUi.MUTED, false);
        LinearLayout.LayoutParams ll = new LinearLayout.LayoutParams(0, -1, 1f);
        ll.setMargins(dp(8), 0, 0, 0);
        p.addView(l, ll);
        TextView n = tv("—", 14, color, true);
        n.setSingleLine(true);
        n.setGravity(Gravity.CENTER_VERTICAL | Gravity.END);
        if (known) glide(n, key, v, "");
        p.addView(n, new LinearLayout.LayoutParams(-2, -1));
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
        head.setPadding(dp(4), dp(14), dp(4), dp(6));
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
        root.addView(head, new LinearLayout.LayoutParams(-1, -2));
        rise(head);

        int i = 0;
        while (i < g.tiles.size()) {
            Tile a = g.tiles.get(i);
            if (a.ruleSummary != null) {                                   // short strategy: full width, six rule columns
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                lp.setMargins(0, 0, 0, dp(6));
                View t = shortTile(a, g.accent, scaleMax);
                root.addView(t, lp);
                rise(t);
                i++;
                continue;
            }
            Tile b = i + 1 < g.tiles.size() && g.tiles.get(i + 1).ruleSummary == null ? g.tiles.get(i + 1) : null;
            LinearLayout row = new LinearLayout(c);
            row.setOrientation(LinearLayout.HORIZONTAL);
            View ta = tile(a, g.accent, scaleMax);
            row.addView(ta, new LinearLayout.LayoutParams(0, -2, 1f));
            rise(ta);
            if (b != null) {
                View tb = tile(b, g.accent, scaleMax);
                LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, -2, 1f);
                bp.setMargins(dp(6), 0, 0, 0);
                row.addView(tb, bp);
                rise(tb);
                i += 2;
            } else {
                i += 1;
            }
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, -2);
            rp.setMargins(0, 0, 0, dp(6));
            root.addView(row, rp);
        }
    }

    private LinearLayout shell(final Tile t) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(12), dp(10), dp(12), dp(10));
        box.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE, PremiumUi.LINE, 14));
        box.setClickable(true);
        box.setOnClickListener(v -> host.open(t.market, t.strategy));
        PremiumUi.tapMotion(box);
        return box;
    }

    private View tile(Tile t, int accent, double scaleMax) {
        LinearLayout box = shell(t);
        LinearLayout top = new LinearLayout(c);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = tv(t.title, 13, PremiumUi.TEXT, true);
        name.setSingleLine(true);
        top.addView(name, new LinearLayout.LayoutParams(0, dp(20), 1f));
        if (t.held > 0) {
            TextView held = tv(String.valueOf(t.held), 11, Color.rgb(8, 12, 18), true);
            held.setGravity(Gravity.CENTER);
            held.setBackground(PremiumUi.rounded(c, accent, Color.TRANSPARENT, 9));
            top.addView(held, new LinearLayout.LayoutParams(dp(18), dp(18)));
        }
        box.addView(top, new LinearLayout.LayoutParams(-1, dp(20)));
        boolean known = !Double.isNaN(t.total);
        TextView value = tv(known ? "0" : (t.error ? "조회 오류" : "—"), 20, tone(t.total, known), true);
        value.setSingleLine(true);
        if (known) glide(value, "tile|" + t.market + "|" + t.strategy, t.total, "");
        box.addView(value, new LinearLayout.LayoutParams(-1, dp(30)));
        IntegratedBoardUi.Bar bar = new IntegratedBoardUi.Bar(c);
        double target = known ? Math.max(-1d, Math.min(1d, t.total / scaleMax)) : 0d;
        Float last = memory.get("tbar|" + t.market + "|" + t.strategy);
        bar.set(last == null ? 0f : last, (float) target, animate);
        memory.put("tbar|" + t.market + "|" + t.strategy, (float) target);
        LinearLayout.LayoutParams bl = new LinearLayout.LayoutParams(-1, dp(6));
        bl.setMargins(0, dp(3), 0, dp(7));
        box.addView(bar, bl);
        LinearLayout foot = new LinearLayout(c);
        foot.setGravity(Gravity.CENTER_VERTICAL);
        Ring ring = new Ring(c);
        Float lastWin = memory.get("ring|" + t.market + "|" + t.strategy);
        float winNow = Double.isNaN(t.win) ? -1f : (float) t.win;
        ring.set(lastWin == null ? 0f : lastWin, winNow, animate, accent);
        memory.put("ring|" + t.market + "|" + t.strategy, Math.max(0f, winNow));
        foot.addView(ring, new LinearLayout.LayoutParams(dp(34), dp(34)));
        LinearLayout nums = new LinearLayout(c);
        nums.setOrientation(LinearLayout.VERTICAL);
        TextView closed = tv(t.closed + "건", 13, PremiumUi.TEXT, true);
        nums.addView(closed, new LinearLayout.LayoutParams(-1, dp(17)));
        TextView sub = tv(known && !Double.isNaN(t.unrealized) && t.held > 0 ? "보유 " + signed(t.unrealized) : "청산", 10,
            t.held > 0 ? tone(t.unrealized, !Double.isNaN(t.unrealized)) : PremiumUi.MUTED, false);
        sub.setSingleLine(true);
        nums.addView(sub, new LinearLayout.LayoutParams(-1, dp(14)));
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(0, -2, 1f);
        nlp.setMargins(dp(9), 0, 0, 0);
        foot.addView(nums, nlp);
        box.addView(foot, new LinearLayout.LayoutParams(-1, dp(34)));
        return box;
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
        if (known) glide(value, "tile|" + t.market + "|" + t.strategy, t.total, "");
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
                String text = empty ? "—" : signed(v);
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
