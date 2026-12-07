package com.artitrade.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/**
 * 1.4.3 (#271, owner 2026-12-07): the three things the owner must know about a strategy, summarised from the history that has piled up (research
 * sections C6 / C7 / C18 / C20 / C68 / C71 - C77 / C84 - C90 of docs/artitrade/research/FINDINGS_INDEX.md, ledger exports of 2026-11-30 and 2026-12-06).
 * Shown at the bottom of each strategy dashboard, one shape per item (good / risk / watch / info) instead of a paragraph. Presentation only: static
 * text, no ledger is read, nothing is written. A statement with a number carries its unit (R24) and the date or window it comes from.
 * When a new export changes a finding, edit the text here in the same commit as the research section (R21).
 */
final class StrategyInsights {
    static final int GOOD = 0, RISK = 1, WATCH = 2, INFO = 3;
    static final String AS_OF = "이력 기준 2026-12-06";

    static final class Item {
        final int kind;
        final String head, detail;

        Item(int kind, String head, String detail) {
            this.kind = kind;
            this.head = head;
            this.detail = detail;
        }
    }

    private StrategyInsights() { }

    private static Item bearOnly() {
        return new Item(WATCH, "하락장 이력만 있음", "상승장·주말 이력이 없어 강세장 성과는 아직 모릅니다");
    }

    /** Exactly three items per dashboard strategy (the test counts them); an unknown key returns an empty list. */
    static List<Item> of(String market, String strategy) {
        ArrayList<Item> out = new ArrayList<>();
        String key = market + "/" + strategy;
        switch (key) {
            case "coin/swap":
                out.add(new Item(GOOD, "백테스트 최종 12,695,392원", "2024-01~2026-11 모의, 시드 2,000,000원, 20% 인출·손실월 보충 포함"));
                out.add(new Item(RISK, "최대 낙폭 10.4% · 2026년 +133,788원", "하루 진입 제한을 풀어 수익도 낙폭도 커졌고, 올해는 거의 제자리입니다"));
                out.add(new Item(INFO, "아직 모의입니다", "실제 주문 전에 주문 대기 수·API 한도·호가 단위부터 확인해야 합니다"));
                break;
            case "coin/ma":
                out.add(new Item(RISK, "2년 백테스트 -86.5%", "30분 MA는 건당 -0.68%. 손절·익절을 어떻게 조합해도 플러스가 못 됩니다"));
                out.add(new Item(INFO, "지금 승률은 군집일 뿐", "연속 익절은 급락 뒤 한 덩어리의 신호입니다. 비율로 믿지 마세요"));
                out.add(new Item(WATCH, "단서: 약세장 + 신호 4개 동시", "코인 24시간 상승 비율 24.3% 이하에서 같은 봉에 MA 신호 4개 이상이면 건당 +0.97% (130건), 앞으로 관찰"));
                break;
            case "coin/trend":
                out.add(new Item(RISK, "2년 백테스트 -61.7%", "30분 마켓트렌드는 건당 -0.95%. 비용을 빼기 전부터 손실입니다"));
                out.add(new Item(WATCH, "변동성 큰 코인이 위험", "ATR10 9% 미만 15건 전승, 9% 이상 14건 중 6승 (2026-11-21~29)"));
                out.add(new Item(RISK, "-15% 손절 한 번이 손실 전부", "29건 합계 -19,694원인데 -15% 손절 2건만 -48,600원입니다"));
                break;
            case "stock/ma":
                out.add(new Item(INFO, "성과 판단 불가: 이력 1건", "30분 +6,036원 1건뿐입니다 (2026-11-30). 숫자에 의미를 두지 마세요"));
                out.add(bearOnly());
                out.add(new Item(RISK, "신호가 매수로 안 이어진 전력", "3번 고쳤습니다(0.2.6·0.3.7·0.8.7). 대기만 쌓이고 매수가 없으면 이상 신호입니다"));
                break;
            case "stock/close":
                out.add(new Item(INFO, "성과 판단 불가: 이력 2건", "+7,193원 2건뿐입니다 (2026-11-30)"));
                out.add(bearOnly());
                out.add(new Item(INFO, "기준 값 고정", "소유자 지시로 매수·매도 기준을 바꾸지 않는 전략입니다"));
                break;
            case "stock/gmo":
                out.add(new Item(INFO, "성과 판단 불가", "2026-11-30 원장에 거래가 없었고, 이후 확인된 거래는 피제이전자(12-03) 1종목입니다"));
                out.add(new Item(WATCH, "분할 매수: 한도를 다 못 채울 수 있음", "시작가보다 0.5%·2% 아래에 나눠 사서, 체결이 일부만 될 수 있습니다"));
                out.add(new Item(INFO, "보유는 16거래일 기준", "보유기간은 16거래일을 한도로 세어 표시합니다"));
                break;
            case "stock/trend":
                out.add(new Item(INFO, "성과 판단 불가: 이력 0건", "2026-11-30까지 거래가 한 번도 없었습니다"));
                out.add(new Item(INFO, "후보가 드문 것이 정상", "RSI20이 30 이하인 종목이 있어야 후보가 됩니다. 그날 최저는 30.6이었습니다"));
                out.add(new Item(RISK, "-15% 손절 폭이 큼", "코인 마켓트렌드는 -15% 손절 2건이 손실 전부였습니다. 같은 손절 규칙입니다"));
                break;
            default:
                break;
        }
        return out;
    }

    /** One small shape per kind: good = filled circle with a check, risk = triangle with a bar, watch = diamond with a dot, info = ring with a dot. */
    static final class Glyph extends View {
        private final int kind;
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final RectF r = new RectF();

        Glyph(Context context, int kind) {
            super(context);
            this.kind = kind;
            float d = context.getResources().getDisplayMetrics().density;
            line.setStyle(Paint.Style.STROKE);
            line.setStrokeCap(Paint.Cap.ROUND);
            line.setStrokeJoin(Paint.Join.ROUND);
            line.setStrokeWidth(2f * d);
        }

        static int color(int kind) {
            return kind == GOOD ? PremiumUi.PROFIT : kind == RISK ? PremiumUi.LOSS : kind == WATCH ? Color.rgb(112, 166, 255) : PremiumUi.MUTED;
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight(), cx = w / 2f, cy = h / 2f, rad = Math.min(w, h) / 2f - 1f;
            int col = color(kind);
            fill.setColor((col & 0x00FFFFFF) | 0x33000000);
            line.setColor(col);
            fill.setStyle(Paint.Style.FILL);
            switch (kind) {
                case GOOD:
                    c.drawCircle(cx, cy, rad, fill);
                    r.set(cx - rad, cy - rad, cx + rad, cy + rad);
                    line.setStyle(Paint.Style.STROKE);
                    c.drawOval(r, line);
                    c.drawLine(cx - rad * 0.42f, cy + rad * 0.02f, cx - rad * 0.08f, cy + rad * 0.38f, line);
                    c.drawLine(cx - rad * 0.08f, cy + rad * 0.38f, cx + rad * 0.46f, cy - rad * 0.32f, line);
                    break;
                case RISK:
                    path.reset();
                    path.moveTo(cx, cy - rad);
                    path.lineTo(cx + rad, cy + rad * 0.82f);
                    path.lineTo(cx - rad, cy + rad * 0.82f);
                    path.close();
                    c.drawPath(path, fill);
                    c.drawPath(path, line);
                    c.drawLine(cx, cy - rad * 0.28f, cx, cy + rad * 0.20f, line);
                    c.drawPoint(cx, cy + rad * 0.52f, line);
                    break;
                case WATCH:
                    path.reset();
                    path.moveTo(cx, cy - rad);
                    path.lineTo(cx + rad, cy);
                    path.lineTo(cx, cy + rad);
                    path.lineTo(cx - rad, cy);
                    path.close();
                    c.drawPath(path, fill);
                    c.drawPath(path, line);
                    fill.setColor(col);
                    c.drawCircle(cx, cy, rad * 0.2f, fill);
                    break;
                default:
                    c.drawCircle(cx, cy, rad, fill);
                    r.set(cx - rad, cy - rad, cx + rad, cy + rad);
                    c.drawOval(r, line);
                    c.drawLine(cx, cy - rad * 0.05f, cx, cy + rad * 0.45f, line);
                    c.drawPoint(cx, cy - rad * 0.42f, line);
                    break;
            }
        }
    }
}
