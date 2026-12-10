# 인수인계서 — 세션명: "1.4.7 이후" (작성 2026-12-10)

새 세션 시작 시 이 파일 → `CLAUDE.md`(R19~R30) → `AGENTS.md` 순으로 읽을 것. 오너는 비개발자, 한국어, **짧게**(주저리 금지), 숫자엔 단위(R24), 가격은 전체 표기, 표는 "한눈에". **버전은 한 자리 숫자만** (`python3 tools/artitrade/next_version.py <직전>` → 다음은 **1.4.8**). APK는 오너가 "apk 줘"라고 할 때만 만들어 `SendUserFile`로 전달. 실주문은 꺼짐(PAPER만, R28).

## 현재 상태
- 브랜치 `claude/vibrant-dirac-nuik1w`, 마지막 소스 커밋 `caf070ce` (1.4.7). **1.4.7 APK 전달 완료** (CI run 47977166110 성공, sha256 파일 확인).
- 직전 전달: 1.4.2(대시보드) · 1.4.3/1.4.4(패턴 카드) · 1.4.5(바이비트 표시·패턴 자동계산·수급매매 수정) · 1.4.6(즉시매수 버튼 전 줄) · 1.4.7(분할 60/25/15, HD건설기계 원장 4주).
- 내부 이슈 #270~#278, GitHub #240~#245. 각 항목: `docs/artitrade/version_issues.json`(entries 끝), `ISSUE_HISTORY.md`, `VERSION_BEHAVIOR_HISTORY.md`, `USER_ACTIVE_POLICY.md`, `USER_STANDING_RULES.md`(R29, R30).

## 빌드·릴리스 절차 (그대로 반복)
1. 소스 커밋·푸시 → `python3 tools/artitrade/validate_governance.py`, `render_dependency_map.py`, `build_source_graph.py`+`validate_dependency_contracts.py` 통과.
2. 직전 워크플로 파일(`.github/workflows/artitrade-1470-trusted-branch-signer.yml`, 트러스트 브랜치 `artitrade-phone-main-v070-live-orders-20261112`에 있음)을 복사해 이름·VERSION·VERSION_CODE(다음 282)·PREVIOUS_*·**SOURCE 해시 2곳**(checkout ref 포함)·산출 파일명·새 시험 이름만 치환. 워크트리 `/tmp/wt_trusted`(없으면 `git worktree add`)에서 커밋 후 `git push origin HEAD:artitrade-phone-main-v070-live-orders-20261112` (push가 곧 빌드 시작; 중복 dispatch 금지).
3. `gh api repos/ohm1121/resale_alpha/actions/runs/<id>` 폴링. 실패 원인 두 가지는 코드 아님: Maven `429`(JVM 단계 jar 다운로드 → 같은 워크플로 `workflow_dispatch` 재실행), 시계 의존 옛 시험(`test_v0580_rest_book_confirm` 등, 시간대 바꿔 재실행).
4. 릴리스 태그 `<버전>` 에셋을 `gh api -H "Accept: application/octet-stream" .../releases/assets/<id>` 로 받아 sha256 확인 → `SendUserFile`. 이후 version_issues 항목을 `CI_VERIFIED`로 바꿔 커밋.
- 로컬 시험: `cd ARTITRADE_ANDROID; export ARTITRADE_DISABLE_CANDLE_REST=1 ARTITRADE_DISABLE_BREADCRUMB=1 PYTHONPATH="$PWD/app/src/main/python:/tmp/artitrade-native:$PWD/ui_tests"; python3 -m pytest ui_tests/<파일> -q -p no:cacheprovider`. 자바는 안드로이드 SDK 없어 CI만 컴파일(순수 클래스는 `javac -cp /tmp/jars/json.jar`로 로컬 가능). 워크플로 목록 밖 옛 시험 6개(test_actual_target_fill_only 등)는 변경 전부터 실패 — 무시.
- 새 파일/변경마다 R20: `python3 tools/artitrade/impact_check.py --files ...` 결과의 REVIEW GROUPS 전부에 `OK:`로 시작하는 판정을 version_issues 항목 `impact_reviewed`에 기재(텍스트 삽입은 파일 서식 유지: `'\n  ],\n  "known_normal"'` 앞에 삽입). R19: `recurrence_check.py`, `recurrence_families.json` 갱신.

## 이번 세션에 만든 것 (파일 위치)
- 대시보드: `StrategyBoardUi.java`(히어로·곡선·개수 띠·시간봉 카드 막대·패턴 카드), `IntegratedBoardUi.java`, `UnifiedVisualActivity.java`(`dashboardList()` 대시보드 전용 목록, 중단 시간봉 숨김 `strategyStopped`), `StrategyInsights.java`·`StrategyPattern.java`(패턴 카드: 1줄 BTC 고정글 12-07, 2·3줄은 체결에서 매번 계산), 헤더 바이비트 점(`link_status_v0760.py` 30초 공개 시간 조회).
- 수급매매(`gmo_d1_preplan_v097.py`): 대기 사유 `wait_reason`, 지각 NXT 계획, 호가 없는 NXT는 체결가·체결량 대용, 호가 메시지로 계획 생성, **5초마다 공식 호가(ka10004) 자동 조회**(`auto_rest_step`), `immediate_buy`(즉시매수 버튼, `gmo_immediate_buy_v145.py` → 서비스 액션 `GMO_IMMEDIATE_BUY_V145`), 분할 `LADDER_FRACTIONS=(0.60,0.25,0.15)`(옛 30/35/35는 `LADDER_FRACTIONS_V0510`, 12-03 보정에만), `gmo_ledger_fix_v146.py`(267270 4주, 1회, 엔진 함수로).
- 종목당 한도 = 운용설정 시드 ÷ 동시보유(`android_operation_bridge.py`가 엔진에 반영). **코드에 고정 금지**(오너 지시).

## 미결·다음 후보 (오너 확인 필요한 것 먼저)
1. **HD건설기계 원장 수정 실제 적용 확인**: 폰에서 앱 시작 후 30초~10분 안에 `GMO_LEDGER_FIX_V146` 감사 행과 `gmo_ledger_fix_v146.json`이 생겨야 함. 다음 내보내기로 확인.
2. **07:50·08:50 계획이 안 만들어진 원인 미확정**(12-08 자료에 오류·사유 없음). 1.4.5부터 `GMO_D1_NO_PLAN_V145`와 `d1_planner_v145` 상태가 남으므로 다음 수급매매 후보일 내보내기에서 확인(`stock/PROJECTGMO_V1.0_account_state.json`, `PROJECTGMO_V1.0_research.sqlite3`의 `gmo_priority_observations`·`gmo_issues`).
3. 패턴 카드 1줄(BTC 추세)은 12-07 기준 고정글(앱에 BTC 추세 값 없음). 실시간화·체결 이력 기반 패턴 확장(ATR·동시신호 수 등 원장에 없는 특징)은 별도 작업, 미착수.
4. 스와핑 스캔 성공 여부(마지막 스캔·오류) 표시는 미착수(바이비트 점은 접속 가능 여부만).
5. 오너 미결정: 분할매수 잔액을 다음 단계로 넘길지(주당 가격이 높으면 한도 일부 미사용).
6. 주식 4개 전략은 이력이 거의 없어 패턴 카드가 "도출 불가" 표시 — 30건 이상 쌓이면 재분석.
7. 실주문 전환은 `docs/artitrade/LIVE_TRADING_PRECONDITIONS.md` 항목 오너 결정 전까지 금지(R28).

## 업로드 분석 요령 (토큰 절약)
- 내보내기는 분할 ZIP. 전부 합치지 말고 `analysis/bundle_index.json`의 `sources[...].fragments`로 **필요한 파일만** 복원(sha256 확인), 출력은 반드시 필터·요약(과거 `STALE_QUOTE_IGNORED` 수백 줄 출력으로 낭비한 적 있음).
- 수급매매 핵심 자료: `gmo_priority_observations`(시각별 호가), `gmo_scan`/`gmo_candidates`(후보 저장 시각), `gmo_issues`, 상태 JSON의 `audit`(종류별 집계 후 필요한 것만).
