# ARTITRADE 인수인계서 — 세션 "1.4.7 이후" (작성 2026-12-18, 마지막 배포 APK 1.8.9)

이 문서는 다음 세션이 이 세션의 작업을 그대로 이어받기 위한 것입니다. 아래 "0. 먼저 읽을 것"부터 순서대로 읽으세요.

## 0. 먼저 읽을 것
1. **프로젝트는 ARTITRADE(자동매매 앱, `ARTITRADE_ANDROID/`)입니다.** 저장소 이름 `resale_alpha`(GitHub `OHM1121/RESALE_ALPHA`)와 옛 루트 README의 "중고거래"는 무관한 흔적입니다(언급 금지).
2. `AGENTS.md`, `CLAUDE.md`, `docs/artitrade/USER_STANDING_RULES.md`(R1~R37), `docs/artitrade/ANSWER_CHECKLIST.md`, `docs/artitrade/TOKEN_SAVING.md`, `docs/artitrade/VERSION_BEHAVIOR_HISTORY.md`.
3. 이 문서 + `docs/artitrade/HANDOFF_APK_TO_EXE_20261213.md`(전략·계좌 지도, 1.4.0~1.8.4 표, 업데이트 규칙 9가지) + `docs/artitrade/APK_TO_EXE_PLAN_20261213.md`.
4. PAPER(모의) 전용. 실제 주문은 꺼져 있고(`real_broker_enabled=false`) 폰·증권사에서 확인했다고 절대 말하지 않습니다(`device_verified=false`). 해시로 잠긴 벤더 코어는 수정 금지.
5. **12-14 이후(12-15~12-18)에 일어난 일은 이 세션이 모릅니다.** 오너에게 최신 상황을 먼저 확인하지 말고, 새 내보내기/메시지가 오면 그것부터 분석하세요.

## 1. 오너와 응대 규칙 (가장 중요)
- 한국어, 짧게, 모든 숫자에 단위(원, %, 건, 일), 가격은 풀 표기(62,886,000원). 이모지 금지. 요약·회고 장황하게 쓰지 않기.
- 오너는 화를 잘 냅니다. 화나는 것: 필요 없는 질문, 확인하지 않은 단정, 길고 복잡한 선택지, 이미 정한 것을 다시 묻기, 대체된 전략을 다시 꺼내기, 오너 말을 못 알아듣고 다른 얘기를 하기. **규칙이 정한 것은 묻지 않고 결정해서 한 줄로 알립니다(R36).** 자료가 없어 확정할 수 없을 때만 "필요한 자료 한 가지"를 말합니다.
- 오너의 폰(S21+)은 **배터리가 부풀어 사용 불가**입니다. 폰에서 무엇을 하라고 하지 마세요. PC(MuMu Player 에뮬레이터)로 이전 중입니다.
- 교체·폐기된 전략은 만들지도 보이지도 않습니다: **코인 마켓트렌드, 기준봉, 판단점수**(R37). **마켓패닉은 한 전략**이며 "조각/sleeve"라고 부르지 않습니다. 이름 표기: 스와핑(롱/숏/채움), 마켓패닉(롱/채움), 후보 번호(1·4·6)는 화면에 쓰지 않음. 시각은 실제 시각, 보유시간 = 실제 매수~매도.
- 자주 걸리는 규칙: R15(모의매매는 실제 절차를 따른다) R16(조용한 시간 작업) R19(재발 확인 `recurrence_check.py`) R20(`impact_check.py` 전·후, 그룹별 `impact_reviewed` 판정, `DEPENDENCY_MAP_GENERATED.md` 재생성) R24(단위·가격 풀 표기) R26(필터는 없앤 손실>없앤 이익일 때만) R27(새 전략은 스와핑 기준선과 같은 조건 비교, 못 이기면 보고 안 함) R33·R34(연구는 개선된 것만, 없으면 `개선 사항 없음`) R35(지정가는 슬리피지 없음, 시장가만) R37(답하기 전 `ANSWER_CHECKLIST.md`).
- 오너는 파일을 PC에서 못 받는 상황이 잦습니다. APK는 `SendUserFile`로 보내고, 필요하면 다운로드 주소 `https://github.com/OHM1121/RESALE_ALPHA/releases/download/<버전>/<버전>.apk`(로그인 없이 받아짐, 확인함)를 같이 줍니다.

## 2. 현재 상태 한눈에
- 최신 배포: **1.8.9** (versionCode 323, 31,637,635바이트, 소스 `59b86e4f7041b580b32cd377e7dd7a3aeaee4f77`, 서명 SHA-256 `37967ed67598f4137045db4a31b16e156993f6c7c88c9d93d0905b27d5f723c6` 항상 동일).
- 개발 브랜치 `claude/vibrant-dirac-nuik1w`(푸시할 때 "repository moved" 안내는 정상). 신뢰 서명 브랜치 `artitrade-phone-main-v070-live-orders-20261112`(워크플로 파일 1개만 올려 빌드, 오너 상시 허용 R9).
- 코인 쪽(스와핑·마켓패닉·코인 MA)은 업비트 공개 시세로 키 없이 돈다. 주식 쪽(수급매매·종가베팅·주식 MA·AT)은 키움 REST/WS 키가 필요하고 오너는 에뮬레이터에 이미 인증해 두었다고 함.
- 오너 PC: Windows x64, 이름 `ONEHM`. 에뮬레이터는 MuMu Player(ARM APK를 번역 실행). 에뮬레이터 CPU가 모자랄 수 있음(앱 평균 코어 1.6개, 최대 2.4개) → MuMu에서 4코어/4GB 이상 권장했음(효과 미확인).

## 3. 이 세션에서 한 일 (히스토리)
### 3-1. 앱 업데이트 (1.4.0 ~ 1.8.9, 모두 서명 빌드·해시 검증 후 오너에게 전달)
상세 표는 `HANDOFF_APK_TO_EXE_20261213.md` 2절(1.4.0~1.8.4). 이후:
| 버전 | 내용 |
|---|---|
| 1.8.5 | 수급매매 보유·체결·매수대기를 키움 엔진이 꺼진 기기에서 복원된 원장 파일로 읽기 전용 표시 |
| 1.8.6 | 주식 AT·주식 MA도 같은 복원 읽기(종가베팅은 자기 DB를 직접 읽어 원래 영향 없음). 주식 마켓트렌드 지갑은 미구현 |
| 1.8.7 | 수급매매 복원 읽기를 계좌 JSON만으로 가볍게, 복원 화면별 결과를 `stock/restored_view_status_v187.json`에 기록 |
| 1.8.8 | **원장 가져오기 직후 프로세스를 즉시 종료**(엔진이 메모리의 옛 원장을 가져온 파일 위에 다시 저장하던 문제), 결과는 다음 시작 때 알림 |
| 1.8.9 | 가져오기 창에 **"수급매매만 복원(권장)"** 추가, 가져올 때 한 번만 도는 초기화 6종의 완료 파일(`files/ARTITRADE_*_DONE.json`) 기록, **주말 통합봉 보완 요청 상한 수정**(`all_venue_complete_v0600.request_cap`) |
- 코인: 1.6.2/1.6.3 업비트 상장폐지 종목 하나가 전체 조회를 막던 오류, 1.6.6 엔진이 멈춘 것으로 보고 앱이 종료되던 문제, 1.6.7/1.6.8 채움 전략(마켓패닉·스와핑 계좌에 5칸 공유, 양보), 후보4 RSI(2) < 10, 1.7.x 화면(전략명 표기, 한글 코인명, 금고, 실제 시각, 지표 기록, 강제매도), 1.8.0 주식 지표 야간 기록, 1.8.1 신호 재생 감사, 1.8.2 BTC 게이트 시세 앱 시작부터 수신.

### 3-2. 연구 (모두 `docs/artitrade/research/`에 기록, 앱에는 채택된 것만 반영)
- **스와핑 + 채움**: 채움은 BTC 1시간 −2% 급락 때 더 내린 코인 3개를 시장가 매수, +3% 지정가 매도, 24시간 정리, 스와핑·패닉 진입이 자리를 못 찾으면 손실 큰 채움부터 정리(양보). 3년 합계 +939,609원(패닉 계정 기준), 스와핑 계정 +1,204,008원(롱만 모델). 2026년 월별 표 산출(고정 400,000원 채움 + 스와핑 복리). `SHORT_TERM_SEARCH_20261212.md` 끝에 기록.
- **손실월 분석**: 스와핑 롱의 RSI(2) ≤ 10 필터가 3년 모두 이전 이상(합계 +6,925,067원 → +9,122,511원). 후보4에 적용(1.6.8).
- **마켓패닉**: 패닉 지정가 + 상대 저평가 + 마켓트렌드 조건 매수 + 채움을 한 계좌에서 운용(동시 12개, 한 코인 한 포지션, 건당 자산의 10%).
- 기타: 복귀 속도·1차 목표 미도달·보유시간·−12% 스톱 영향 분석 등은 세션 앞부분(0.6.9 이후 세션에 위임)에서 `research/` 파일로 남음.

### 3-3. 오류이력·원장 이전 (S21+ → PC 에뮬레이터)
- 원장 이전 절차를 앱 안에 만들었음: 설정 서랍 > 관리 > **전체 원장 백업**(29MB 이하 ZIP 파트) / **원장 가져오기**(폴더 선택). 키·비밀번호는 백업에 없으므로 새 기기에서 다시 입력.
- MuMu 문제 정리: ARM 전용 APK라 일반 AVD는 불가, MuMu만 가능. 폴더 선택에서 `Download` 루트는 "안전하지 않음"으로 거절 → **하위 폴더**(예: `Download\원장`)를 고를 것. 드래그 앤 드롭은 안 됨(MuMu 공유 폴더 사용).
- **12-14 주식 오류이력으로 찾은 근본 원인**: 가져오기 뒤에도 앱이 살아 있어 수급매매 엔진이 메모리의 빈 계좌를 복원 파일 위에 다시 저장 → 1.8.8에서 즉시 종료로 해결(미검증). 한 번만 도는 초기화의 완료 파일이 원장 폴더 밖(`files/`)에 있어 새로 깐 앱에서 가져오면 첫 시작에 초기화될 수 있음 → 1.8.9에서 가져올 때 기록.
- 코인 MA 미매수 원인(12-14 코인 오류이력): 마지막 매수 12-10 15:29. **12-10 19:00 ~ 12-13 09:32(약 62시간) 모든 판정이 `TICK_UNAVAILABLE`**(검증된 체결 없음, 하루 약 27,000건), 같은 시기 `NATIVE_BOOK_PROCESSING_TIMEOUT` 654건. 12-13 10:00 이후는 정상 거절(`OLD_COMPLETED`)만 있고 신호 자체가 없었음. 폰이 멈춘 원인은 그때 폰 오류이력이 없어 미확정.
- 주말 봉·이력 보완 정지(12-14 주식 오류이력): `offhours_al_v0600.json`의 12-11이 662종목 중 495개에서 멈춤(주말 쪽수 6 × 2프레임 × 662 = 7,944건 > 하루 상한 6,000건). 1.8.9에서 상한을 `max(6000, 종목수 × 프레임 × 쪽수 × 2)`로. 이미 멈춘 12-11 남은 167개는 다시 돌지 않음(최신 거래일만 처리).
- **수급매매 1차 매도(12-14 오전, 오너 질문)**: 데이터상 **체결됨**. HD건설기계(267270) 12-14 09:01:48 1주 @84,700원(매수가 81,400원 대비 +4.05%, `RESTING_TP_FILL_V0560`, 순수익 3,106원). 이 종목 1차 목표는 점수 60 등급이라 5%가 아니라 4%(TP4), 1차 매도량은 총 4주의 20%(0.8) → 최소 1주. 첫 고가봉은 오늘 09:00 5분봉(고가 86,800원 = +6.6%), 12-08 매수 후 12-13까지 최고가는 84,400원이라 놓친 구간 없음. 1차 매도는 0.5.6부터 "매수가 × 목표를 호가단위로 올린 가격의 고정 지정가, 실제 시세가 그 가격 이상이면 그 가격으로 체결, 앱이 못 본 접촉은 5분봉 고가로 보충(`catch_up`)" 방식이다.
  - **오너가 화면에서 무엇이 안 보였는지는 확인하지 못했다.** 오너 설명("5% 올랐는데 1차 매도가 안 됨")과 데이터가 어긋남 → 체결이력 화면 표시 문제인지 오너의 기대(5%)와 실제(4%) 차이인지 확인 필요.
  - 잠재 결함(오늘 결과는 안 바뀜): 남은 3주의 `protected_peak`가 84,900원인데 실제 고가는 86,800원. 엔진은 3초보다 묵은 시세를 통째로 무시하므로(`STALE_QUOTE_IGNORED`) 고점이 갱신되지 않아 "고점 −3%" 기준이 낮게 잡힌다. 고치는 방향: 보유 종목의 실제 체결가를 고점 갱신 근거로만 신선도 없이 반영(0.5.6의 resting TP와 같은 논리, 주문 생성은 신선도 규칙 유지).

### 3-4. exe 전환 (별도 세션 "apk to exe", 세션 ID `session_013jeigJtreRnvshzDMBQwbM`)
- 계획서 `APK_TO_EXE_PLAN_20261213.md`, 인수인계서 `HANDOFF_APK_TO_EXE_20261213.md`. 방식: 엔진은 PC에서 그대로(Python), 화면은 폰과 똑같이 그리는 PC용 렌더러로 새로 이식(권장 안 A). 오너의 PC 사양은 모름.
- M0 결과(그 세션 보고, 브랜치 `claude/exe-m0-spike`): Python 모듈 210/210 import 성공(3.11·3.13), `callAttr` 31종 39곳, Python→Java 역호출 4개 모듈. 미통과: 폰 스크린샷 대비 픽셀 비교(기준 이미지 없음). 오너 확인 필요 항목: 폰 스크린샷+글꼴·해상도, 키움 허용 IP, exe 서명 여부, 폰 종료 시점, 창 크기 정책. 속도 측정(프레임 16.7ms 이하, 호출 지연, 시작 시간, 24시간 메모리)을 계획서에 추가하자고 제안했으나 오너 답변 없음.
- PC 원격 접근: 오너 PC `ONEHM`의 `Desktop`, `Downloads`, `artitrade apk` 폴더가 Remote Control 목록에는 있으나 클라우드 세션에 제공되지 않는 상태(`not_available`). 데스크톱 앱 업데이트 후에도 같았음. 우회: PC의 Claude 데스크톱 앱에서 로컬 세션을 열고 "Enable remote control by default"를 켜서 폰으로 지시.

## 4. 미해결·다음에 할 일 (우선순위)
1. **오너 응답 대기**: 수급매매 1차 매도(위 3-3) — 어느 화면에서 무엇이 안 보였는지. 보이면 즉시 그 화면 경로를 확인(`UnifiedVisualActivity.ledger()` → `stock.at.ledger.gmo`, 엔진이 켜져 있으면 GMOService 스냅샷).
2. 원장 가져오기가 실제로 성공했는지 확인(1.8.8/1.8.9). 안 됐으면 화면에 나오는 사유 코드와 `stock/restored_view_status_v187.json`, `files/ARTITRADE_*_DONE.json`을 보세요. 오너가 새로 보내는 내보내기부터 분석.
3. 수급매매 `protected_peak` 갱신 보완(3-3의 잠재 결함) — 오너가 원하면 구현(`gmo_held_exit_v0550.py`의 `record_ingress`/`apply_touches`와 같은 패턴, 시험은 실제 `projectgmo.engine.Engine`로).
4. 코인 시세 처리 정지 자동 복구 감시(모든 판정이 10분 넘게 `TICK_UNAVAILABLE`이면 시세 재연결) — 제안만 했고 오너가 답하지 않음.
5. 주식 마켓트렌드 지갑의 복원 읽기 미구현. 종가베팅은 불필요.
6. exe 전환(별도 세션)과 에뮬레이터 속도 측정, `request_cap`으로 이미 멈춘 과거 날짜의 보완은 재개되지 않음.
7. 이 세션은 12-14 이후를 보지 못했습니다. 위 어느 항목이든 오너의 최신 자료가 우선.

## 5. 반드시 알아야 할 구조·함정
- **원장 폴더**: 앱 데이터 `files/ARTITRADE_PHONE_MAIN_V070`. 보호장치: 에폭 마커 `ARTITRADE_FRESH_EPOCH_V106.json`(COMMITTED), 증인 2개(SharedPreferences `artitrade_fresh_epoch_applied_v106`, `artitrade_ledger_guard_v002`) + 디스크 증인 `files/ARTITRADE_LEDGER_GUARD_V002.json`, 단조 보호 `ledger_rollback_guard_v002.verify_json`. 손으로 파일을 복사하면 거절된다.
- **한 번만 도는 초기화**: `ledger_reset_v114`(+GMO v116), `v0130`, `history_reset_v0140`, `candidate_reset_v0150`, `legacy_purge_v012`. 완료 파일은 `files/`(원장 폴더 밖)에 있어 백업에 안 들어간다. 이 파일이 없으면 시작 때 지갑·수급매매 계좌가 시드로 초기화된다.
- **엔진이 화면 값을 만드는 구조**: 주식 화면(수급매매·AT·MA)은 키움 주식 러너가 있어야 값이 나온다. 코인 스와핑·마켓패닉은 자기 DB를 읽는 허브(`swap_hub_v133`, `market_panic_ledger_v159`), 종가베팅은 `stock/close/AT_CLOSE_PAPER.sqlite3`를 직접 읽는다.
- **수급매매 계좌 파일**: `stock/PROJECTGMO_V1.0_account_state.json`(positions/orders/fills/buy_fills/audit 포함) + `PROJECTGMO_V1.0_research.sqlite3`. 엔진 로직은 벤더 코어 `projectgmo/engine.py`(수정 금지, 오버레이만): 1차 매도 `_trigger_first_tp`는 `gmo_resting_tp_v0560`이 지정가 방식으로 대체. 점수 구간에 따라 1차 목표 4/5/7%.
- **키움 REST 호출 한도**: 2026-12-09 공지로 시세/차트 TR이 초당 3회로 감축(복구 시점 미공지). 앱은 하나의 공유 속도(1.4.8)로 호출.
- **GitHub 제약**: GraphQL 막힘(`gh release download`, `gh pr` 불가) → `gh api repos/.../releases/tags/<v>`로 자산 id를 얻고 `gh api -H "Accept: application/octet-stream" .../releases/assets/<id>`로 받는다. 재실행: `gh api -X POST repos/ohm1121/resale_alpha/actions/runs/<id>/rerun-failed-jobs`.
- **CI 함정**: (1) 워크플로 복사 시 `SOURCE`와 `ref` 둘 다, `VERSION/VERSION_CODE/PREVIOUS_*`, 트리거 `paths`와 `concurrency` 그룹 이름을 새 파일명으로 바꾸지 않으면 빌드가 시작되지 않는다. (2) 새 시험 파일은 시험 목록에 추가. (3) 시험의 문자열 검사 때문에 코드 문장을 바꾸면 옛 시험이 깨진다 — 같이 고칠 것. (4) JVM 시험 단계의 `json.jar` 다운로드(Maven Central)가 429로 실패할 수 있다(재시도 옵션은 넣어 둠, 그래도 실패하면 실패한 작업 재실행). (5) 같은 버전 태그 재실행은 게시 단계에서만 실패(APK는 이미 배포됨).
- **로컬 시험 환경**: `cd ARTITRADE_ANDROID; export PYTHONPATH=app/src/main/python:ui_tests:<벤더 코어 경로> ARTITRADE_DISABLE_BREADCRUMB=1; python3 -W ignore -m unittest ui_tests.<이름>`. 이 환경에서 원래 실패하는 시험(변경과 무관): `test_v053_post_sale_high`, `test_v054_research`, `test_v082_lazy_partial_exit`, `test_v085_paper_only_regression`, `test_v085_exit_pnl_parity`, `test_v0680_one_freshness_rule`, `test_v038_market_live_ui` 1건, `test_v0670_closing_auction_not_missing` 3건. 시험은 임시 DB·임시 폴더로만 하고 실제 백업으로 확인한 것이 아님을 보고에 명시.
- 임시 작업 폴더(`/tmp/claude-0/s/.../scratchpad`)는 사라질 수 있다. 오래 쓸 분석 스크립트는 `tools/artitrade/analysis/`에 있다.

## 6. 변경 절차 (매 업데이트마다)
1. `python3 tools/artitrade/recurrence_check.py <단어>`(R19), `python3 tools/artitrade/impact_check.py --files <파일>`(R20) 전·후.
2. 계획 A·B 비교(R14)를 이슈 `notes`에 기록. 코드 + 시험 추가.
3. 스펙 JSON → `python3 tools/artitrade/add_release_entry.py <스펙.json>` → `render_dependency_map.py` → `validate_dependency_contracts.py` → `validate_governance.py`. 새 Python 파일은 `dependency_graph.json`의 `PYTHON_RUNTIME`에 등록. `VERSION_BEHAVIOR_HISTORY.md`에 절 추가(R17).
4. 버전: `app/build.gradle`의 versionCode/versionName(숫자만, `next_version.py`). 커밋 메시지 끝에 `Co-Authored-By: Claude <noreply@anthropic.com>`와 `Claude-Session: <세션 주소>` 두 줄.
5. 개발 브랜치 푸시 → 신뢰 브랜치에 이전 버전 워크플로를 복사한 `artitrade-NNN0-trusted-branch-signer.yml` 한 개만 올림 → CI 성공 확인 → REST로 `.apk/.sha256/.txt` 받기 → `sha256sum -c`, `signer_sha256`, `real_broker_enabled=false`, `device_verified=false` 확인 → `SendUserFile`.
6. 보고는 짧게: 원인(근거 파일과 숫자), 고친 것, 못 확인한 것(폰/에뮬레이터 동작은 항상 미확인), 오너가 할 일.
