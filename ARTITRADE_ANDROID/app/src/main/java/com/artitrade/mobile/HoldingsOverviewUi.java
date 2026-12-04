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
 * 1.2.4 (#249): top of the integrated holdings page: a donut of the holdings per strategy (the sweep grows once per visit, the centre number glides) and
 * next to it the summed holding result with three shape counters (profit / loss / not valued). Replaces the two text-and-bar rows. Presentation only.
 */
final class HoldingsOverviewUi {
    static final class Slice {
        final String label;
        final int count;
        final int color;
        Slice(String label, int count, int color) {
            this.label = label;
            this.count = count;
            this.color = color;
        }
    }

    private final Context c;
    private final float density;
    private final Map<String, Float> memory;
    private final boolean animate;
    private final LinearLayout root;

    HoldingsOverviewUi(Context context, ArrayList<Slice> slices, int total, double sum, boolean sumKnown, int profitN, int lossN, int unknownN, Map<String, Float> memory) {
        this.c = context;
        this.memory = memory;
        this.density = context.getResources().getDisplayMetrics().density;
        float scale = 1f;
        try {
            scale = Settings.Global.getFloat(context.getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
        } catch (Exception ignored) { }
        animate = scale > 0f;
        root = new LinearLayout(context);
        root.setGravity(Gravity.CENTER_VERTICAL);
        root.setPadding(dp(14), dp(12), dp(14), dp(12));
        root.setBackground(PremiumUi.rounded(context, PremiumUi.SURFACE, PremiumUi.LINE, 16));
        Donut donut = new Donut(context, slices, total);
        final boolean firstVisit = !memory.containsKey("holdings|donut");              // the sweep and the rise-in play once per visit, not at every refresh
        donut.set(0f, animate && firstVisit);
        memory.put("holdings|donut", 1f);
        root.addView(donut, new LinearLayout.LayoutParams(dp(92), dp(92)));
        LinearLayout right = new LinearLayout(context);
        right.setOrientation(LinearLayout.VERTICAL);
        TextView value = tv(sumKnown ? "0" : "—", 26, tone(sum, sumKnown), true);
        value.setSingleLine(true);
        if (sumKnown) glide(value, "holdings|sum", sum);
        right.addView(value, new LinearLayout.LayoutParams(-1, dp(34)));
        LinearLayout counters = new LinearLayout(context);
        counters.setGravity(Gravity.CENTER_VERTICAL);
        counters.addView(counter(profitN, PremiumUi.PROFIT), new LinearLayout.LayoutParams(0, dp(28), 1f));
        LinearLayout.LayoutParams l2 = new LinearLayout.LayoutParams(0, dp(28), 1f);
        l2.setMargins(dp(6), 0, 0, 0);
        counters.addView(counter(lossN, PremiumUi.LOSS), l2);
        LinearLayout.LayoutParams l3 = new LinearLayout.LayoutParams(0, dp(28), 1f);
        l3.setMargins(dp(6), 0, 0, 0);
        counters.addView(counter(unknownN, Color.rgb(120, 132, 150)), l3);
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(-1, dp(28));
        cp.setMargins(0, dp(8), 0, 0);
        right.addView(counters, cp);
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(0, -2, 1f);
        rp.setMargins(dp(14), 0, 0, 0);
        root.addView(right, rp);
        if (animate && firstVisit) {
            root.setAlpha(0f);
            root.setTranslationY(dp(10));
            root.animate().alpha(1f).translationY(0f).setDuration(360).setInterpolator(new DecelerateInterpolator(1.8f)).start();
        }
    }

    View view() { return root; }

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

    private static String signed(double v) {
        long r = Math.round(v);
        return (r > 0 ? "+" : "") + NumberFormat.getIntegerInstance(Locale.KOREA).format(r);
    }

    private static int tone(double v, boolean known) {
        return !known ? PremiumUi.MUTED : v > 0 ? PremiumUi.PROFIT : v < 0 ? PremiumUi.LOSS : PremiumUi.TEXT;
    }

    private void glide(final TextView t, final String key, final double to) {
        Float last = memory.get(key);
        final double from = last == null ? 0d : last;
        memory.put(key, (float) to);
        t.setText(signed(to) + "원");
        if (!animate || Math.abs(from - to) < 0.5d) return;
        ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
        a.setDuration(650);
        a.setInterpolator(new DecelerateInterpolator(1.6f));
        a.addUpdateListener(v -> t.setText(signed(from + (to - from) * (float) v.getAnimatedValue()) + "원"));
        a.start();
    }

    private View counter(int n, int color) {
        LinearLayout p = new LinearLayout(c);
        p.setGravity(Gravity.CENTER);
        p.setBackground(PremiumUi.rounded(c, (color & 0x00FFFFFF) | 0x1C000000, (color & 0x00FFFFFF) | 0x4D000000, 14));
        View dot = new View(c);
        dot.setBackground(PremiumUi.rounded(c, color, Color.TRANSPARENT, 4));
        p.addView(dot, new LinearLayout.LayoutParams(dp(8), dp(8)));
        TextView t = tv(String.valueOf(n), 14, PremiumUi.TEXT, true);
        LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(-2, -2);
        tp.setMargins(dp(7), 0, 0, 0);
        p.addView(t, tp);
        return p;
    }

    /** Donut of the holdings per strategy; the sweep grows from 0 to the full circle, the number of holdings sits in the middle. */
    static final class Donut extends View {
        private final ArrayList<Slice> slices;
        private final int total;
        private float progress = 1f;
        private final Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        Donut(Context context, ArrayList<Slice> slices, int total) {
            super(context);
            this.slices = slices;
            this.total = total;
            float d = context.getResources().getDisplayMetrics().density;
            ring.setStyle(Paint.Style.STROKE);
            ring.setStrokeWidth(10f * d);
            ring.setStrokeCap(Paint.Cap.BUTT);
            text.setTextAlign(Paint.Align.CENTER);
            text.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
            text.setColor(PremiumUi.TEXT);
            text.setTextSize(24f * d);
        }

        void set(float from, boolean animate) {
            progress = animate ? 0f : 1f;
            invalidate();
            if (!animate) return;
            ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
            a.setDuration(900);
            a.setInterpolator(new DecelerateInterpolator(1.5f));
            a.addUpdateListener(x -> {
                progress = (float) x.getAnimatedValue();
                invalidate();
            });
            a.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight(), s = ring.getStrokeWidth() / 2f + 1f;
            r.set(s, s, w - s, h - s);
            ring.setColor(Color.rgb(24, 30, 40));
            canvas.drawOval(r, ring);
            if (total > 0) {
                float gap = slices.size() > 1 ? 3f : 0f, start = -90f, sweepAll = 360f * progress;
                for (Slice sl : slices) {
                    if (sl.count <= 0) continue;
                    float span = 360f * sl.count / total;
                    float draw = Math.max(0f, Math.min(span, sweepAll - (start + 90f)) - gap);
                    if (draw > 0f) {
                        ring.setColor(sl.color);
                        canvas.drawArc(r, start + gap / 2f, draw, false, ring);
                    }
                    start += span;
                }
            }
            canvas.drawText(String.valueOf(total), w / 2f, h / 2f + text.getTextSize() * 0.36f, text);
        }
    }
}
