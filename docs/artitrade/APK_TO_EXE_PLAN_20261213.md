# APK → exe 작업계획서 (2026-12-13, 세션 "apk to exe"용, 작성: 같은 코드베이스를 아는 쪽이 자기 자신을 위해)

오너 요구: 지금 앱을 PC에서 exe로 돌린다. **기능·화면(UI)·애니메이션을 지금과 똑같이** 가져가고, 원장은 전부 가져간다.
작업 방식: **이 계획서(단계별 체크리스트) + 실시간 코딩 처리(한 단계씩 코딩 → 즉시 검증 → 체크박스 갱신 → 커밋)** 두 가지를 같이 써서 실수를 줄인다.
이유: S21+ 배터리 팽창, 에뮬레이터(MuMu) 방식은 파일 이동·ARM 문제로 막힘(원장 가져오기 1.8.4까지 만든 상태).

## 0. 지키는 것 (불변)
- PAPER만. 실주문은 계속 꺼 둔다(R28). `real_broker_enabled=false`, 기기·증권사 검증을 했다고 말하지 않는다(`device_verified=false`).
- 해시로 잠긴 벤더 코어(`app/src/main/assets/live_bridge_v071`, `strategy_v070`, `android_live_bridge`)는 **수정하지 않는다**. 고쳐야 하면 코어 패치 절차 + 오너 승인.
- 폰 APK는 계속 유지·빌드한다(PC 이전이 끝나고 오너가 끌 때까지). 전략 규칙·숫자는 이식하면서 바꾸지 않는다.
- 이름·표기 규칙(R37): 마켓패닉은 한 전략(조각 금지), 스와핑(롱/숏/채움), 마켓패닉(롱/채움). 교체된 전략(마켓트렌드·기준봉·판단점수)은 만들지도 보이지도 않는다.
- 오너 응대: 짧게, 숫자엔 단위(R24), 질문은 규칙이 정하지 않은 것만(R36), 모르면 "미확인"이라고 쓴다. 토큰 절약(`TOKEN_SAVING.md`).
- 시작 전 읽을 것: `AGENTS.md`, `CLAUDE.md`, `USER_STANDING_RULES.md`, `ANSWER_CHECKLIST.md`, `VERSION_BEHAVIOR_HISTORY.md`, 이 문서. 변경마다 R19(recurrence_check)·R20(impact_check) 적용.

## 1. 측정한 현황 (2026-12-13, 이 저장소에서 직접 센 값)
| 항목 | 값 |
|---|---|
| Java 코드 | 21,572줄. 최대 `UnifiedVisualActivity` 10,112줄, `UnifiedTradingService` 1,534줄, `IntegratedBoardUi` 701줄, `ShortBoardUi` 694줄 |
| 직접 그리는 화면 | `View`를 상속한 클래스 29개, `onDraw`가 있는 파일 10개 (Canvas·Paint·Path·RectF·LinearGradient Shader·PathMeasure 사용) |
| 애니메이션 | `ValueAnimator` 4곳, `DecelerateInterpolator` 5곳, `PathInterpolator` 2곳, `OvershootInterpolator`·`TranslateAnimation`·`RippleDrawable` 각 1곳. 관련 파일: `UnifiedVisualActivity`, `ShortBoardUi`, `IntegratedBoardUi`, `StrategyBoardUi`, `HoldingsOverviewUi`, `PremiumUi` |
| 안드로이드 전용 기능 | `SharedPreferences` 162곳, `AndroidKeyStore`(`SecureBox`), 포그라운드 서비스·알림·`WakeLock`·`PowerManager`, `ConnectivityManager` 콜백, `DocumentsContract`(폴더 선택), `AlertDialog`·`PopupMenu`·`EditText` |
| Python 엔진 | 모듈 198개(버전 접미사 `_vNNN`), 표준 라이브러리 위주(`sqlite3`, `threading`, `urllib`, `asyncio`, `decimal`) |
| Java ↔ Python 경계 | `callAttr` 약 40종(`run_json`, `snapshot`, `make_bundle`, `hub_records_ui`, `set_live`, `manual_paper_sell`, `restore_json` …). 파일: `StrategyRuntimeBridge`(25), `LedgerAntiRollbackV002`(23), `UnifiedVisualActivity`(17) |
| 기타 | `HubServer`(포트 8765, Tailscale용), `MainActivity`의 `WebView`(`assets/dashboard.html` 43 KB, 구 화면 가능성) |

**미확인(0단계에서 확인):** 벤더 코어가 Chaquopy/안드로이드 모듈에 의존하는지, 키움 REST 접속 IP 제한 여부, 폰 화면에 쓰인 글꼴, 애니메이션 전체 목록(위 개수는 문자열 검색 값이라 누락 가능), `dashboard.html`이 아직 쓰이는지.

## 2. 방식 비교 (R14: 계획 A·B·C, 가장 합리적인 것 채택)
| 안 | 내용 | 장점 | 위험 |
|---|---|---|---|
| **A (권장)** | 엔진(Python)은 PC에서 그대로 실행하고, 화면은 "폰 화면 그대로"를 그리는 PC용 렌더러로 새로 이식. 둘 사이는 지금의 `callAttr` 경계를 로컬 호출로 유지 | 엔진·원장·규칙을 건드리지 않음. 화면만 골든 이미지로 검증 가능 | 화면 이식량이 큼(커스텀 View 29개) |
| B | 안드로이드 프레임워크 흉내(shim) 위에서 Java 화면 코드를 그대로 구동 | 코드 재사용 | shim 자체가 큰 프로젝트, 작은 차이가 숨은 오류가 됨 |
| C | exe 안에 에뮬레이터/안드로이드 런타임을 넣음 | 구현이 쉬움 | 사실상 지금 MuMu 방식. 느리고 파일 이동 문제 그대로 |
- 채택: **A**. 단 렌더 기술은 0단계 스파이크로 정한다. 안드로이드 2D 그리기(Canvas)는 Skia 기반이라, Skia 계열(예: Compose Desktop/Skija, skia-python) 후보가 픽셀 동일성에 유리할 **가능성**이 있다. 확인 전에는 단정하지 않는다.
- 폐기 조건: 스파이크에서 대표 화면 1개가 골든 이미지와 허용 오차 안으로 안 맞으면 B/C를 다시 비교한다.

## 3. exe로 바꿀 때 오류가 날 수 있는 부분 (영역 → 깨지는 지점 → 막는 방법)
| # | 영역 | 깨질 수 있는 지점 | 방지·검증 |
|---|---|---|---|
| 1 | 인코딩 | Windows 기본 `cp949`. `open()`에 `encoding` 없으면 한글 원장·JSON이 깨짐. `\r\n` 줄바꿈 | 모든 파일 접근을 `encoding="utf-8"`로 점검(grep으로 누락 찾기). 줄바꿈 변환 금지(`.gitattributes`), 벤더 코어 해시가 줄바꿈에 민감 |
| 2 | 파일 잠금 | SQLite WAL, `os.replace`가 Windows에서 `PermissionError`. 백신·탐색기가 파일을 잡음 | 원자적 교체 로직에 재시도, 원장 폴더를 백신 제외 안내, 동시 실행 방지 락 |
| 3 | 경로 | 한글·공백·긴 경로(260자), 대소문자 구분 차이, `files/` 기준 경로 가정 | 앱 데이터 폴더를 한 곳으로 고정(`%APPDATA%\ARTITRADE`), 경로 생성 함수 하나로 통일 |
| 4 | 원장 보호장치 | 에폭 마커 + 증인 2개(SharedPreferences) + 디스크 증인 + 단조 보호가 PC에서는 저장소가 없음. 이전 때 거절 | PC용 증인 저장소(JSON 파일 + 잠금) 구현. 이전은 `ledger_import_v183`와 같은 재기준 규칙. 가져온 원장이 `ledger_rollback_guard_v002.verify_json`을 통과하는지 시험 |
| 5 | 비밀 저장 | `AndroidKeyStore`(`SecureBox`)는 PC에 없음. 기존 암호문은 이전 불가 | Windows DPAPI/자격 증명 관리자로 대체. 키는 이전하지 않고 다시 입력(이미 정책). 평문 파일 저장 금지 |
| 6 | 시간·절전 | PC 절전·최대 절전에서 엔진이 멈춰 원장에 시간 구멍. 타이머 해상도 차이. KST 처리 | 절전 방지(`SetThreadExecutionState`), 재개 시 누락 구간 복구 로직(폰의 Doze 대응 코드 `WakeLock`/서비스 재시작을 대응표로 옮김). 실제 시각만 기록(R37) |
| 7 | 서비스·알림 | 포그라운드 서비스, 알림 채널, 앱 종료 뒤 복구 알림 | 트레이 아이콘 + Windows 토스트, 자동 시작(작업 스케줄러), 단일 실행 락, 비정상 종료 복구 알림 |
| 8 | 네트워크 | `ConnectivityManager` 콜백 기반 연결 진단(`net_diag`, `link_status`)이 없음. 프록시·방화벽·TLS 인증서 번들 | 연결 진단을 PC API로 대체하고 같은 기록 형식 유지. `certifi` 번들. 증권사 허용 IP가 있으면 PC 고정 IP 필요(확인) |
| 9 | 글꼴·글자 폭 | 폰 글꼴과 Windows 글꼴이 달라 줄바꿈·폭·세로 위치가 변함 | 폰에서 쓰는 글꼴을 확인해 exe에 번들. 글자 측정 방식(폭·ascent) 동일화 |
| 10 | 해상도·배율 | `dp` 단위 + `density`. PC는 모니터 배율 100/125/150%, 창 크기 변경 | **(오너 결정 §8) PC 화면 기준으로 설계.** 14인치 노트북(논리 해상도 약 1280×720~1536×864)을 기본으로, 폭에 따라 칸 수가 바뀌는 반응형 배치, 자유 크기 창. 배율 100/125/150%에서 깨짐 없는지 화면 캡처로 확인 |
| 11 | 직접 그리기 | Canvas·Paint·Path·LinearGradient·PathMeasure·텍스트 그리기 API 차이(안티앨리어싱, 선 끝, 그라디언트 보간) | 화면별 골든 이미지(폰 스크린샷)와 픽셀 차이 허용치를 미리 정하고 CI에서 비교 |
| 12 | 애니메이션 | 프레임 수 기준으로 만들면 PC 주사율(60/144Hz)마다 속도가 달라짐. Android 보간기(Decelerate/Overshoot/PathInterpolator) 수식 차이. 리플·`TranslateAnimation` | **시간 기반**(경과 시간 → 값)으로 구현. 보간기 수식을 표로 만들어 값 단위로 대조. 시작·중간·끝 프레임 캡처 비교. 모든 애니메이션 목록을 먼저 만든다 |
| 13 | 입력 | 터치(길게 누름·스와이프·`GestureDetector`) → 마우스·휠·키보드, 한글 IME 조합(`EditText`, `TextWatcher`) | 입력 목록을 화면별로 만들고 동작표 작성. 한글 입력 시험 |
| 14 | 폴더·파일 선택 | `DocumentsContract`(SAF) 대신 파일 대화상자 | `ledger_import_v183`의 파트 찾기·검증 로직을 그대로 쓰고 선택 UI만 교체 |
| 15 | Python 환경 | Chaquopy의 Python 버전·모듈과 PC CPython 차이. 벤더 코어가 안드로이드 모듈을 가정할 가능성 | 0단계: PC에서 모든 모듈 `import` 시험, 실패 목록 작성 |
| 16 | 시험 체계 | `ui_tests` 다수가 Java 소스 문자열을 검사하는 형태. exe 쪽에는 무용 | exe용 새 시험(엔진은 기존 Python 시험 재사용, 화면은 골든 비교). CI에 Windows 러너 추가 |
| 17 | 배포 | 서명 없는 exe의 SmartScreen 경고, 백신 오탐(패키징 도구 특성), 업데이트 방법 | 서명 여부는 오너 결정 항목. 오탐 확인, 롤백 가능한 설치 방식 |
| 18 | 보안 | `HubServer`(8765)·Tailscale 가정 코드가 PC에서 포트를 열 수 있음 | PC에서는 로컬 루프백만, 외부 노출 금지(기본 비활성) |
| 19 | 동시 실행 | 폰과 PC가 같은 계정으로 동시에 주문·기록 | PAPER라서 주문은 없지만 같은 신호의 이중 기록 혼동 가능. 폰을 끄는 시점을 오너와 합의, 전환 기간에는 기록 출처 표시 |
| 20 | 자원 | 장시간 가동 시 스레드·파일 핸들·메모리 누적(폰에서 메모리 부족이 있었음) | 24시간 연속 구동 시험, 핸들·메모리 추이 기록 |

## 4. 단계와 완료 기준 (체크박스는 한 단계가 끝날 때마다 같은 커밋에서 갱신)
**실시간 코딩 처리 규칙(모든 단계 공통):** 코딩 전에 이번 단계 목표 한 줄 + 위험 한 줄을 기록 → 작은 단위로 코딩 → 바로 시험·비교 → 결과(숫자·이미지 경로)를 이 문서의 해당 칸에 붙임 → 커밋. 통과 못 한 칸은 "미확인/실패"로 남기고 다음 단계로 넘어가지 않는다.

- [x] **M0 조사·스파이크 (코드 변경 없음)** — 완료(2026-12-13). 오너 결정(§8)으로 "폰 스크린샷 픽셀 비교"가 기준에서 빠져 막힌 칸 해소. 결과 §7.
  - [x] 안드로이드 의존 인벤토리 → `docs/artitrade/exe/M0_INVENTORY_20261213.md`
  - [x] PC CPython import 시험 210/210(3.11·3.13), 벤더 코어 해시 일치
  - [x] 렌더 후보 2개 측정(Skia / Qt 차이 평균 0.05~0.15/255). 기술: **Skia 1순위**, 폰 대비 픽셀 비교는 기준에서 제외(§8)
  - [x] `dashboard.html` 미사용, IP 제한 확인(§8: 집 IP 등록 완료), 폰 글꼴은 더 이상 기준 아님(PC 글꼴 사용)
  - [x] 결정 목록 확정 → 전부 오너가 답함(§8)
- [ ] **M1 엔진 PC 구동(화면 없이)** — 상태: **진행 중(코드 완료, 원장 비교 대기)**. 코드: `ARTITRADE_PC/`
  - [x] PC 호스트: 벤더 코어를 자바와 똑같이 풀고 해시 검증(`core.py`), 경로 한 곳(`paths.py`, `%APPDATA%\ARTITRADE`), UTF-8 강제 재실행, 단일 실행 잠금, 실주문 플래그 항상 꺼짐 확인 후 시작(`host.py`)
  - [x] 역호출 4개 모듈 대체(`shims.py`): SharedPreferences가 담던 연결 상태·MA 대기·정지 상태를 `pc_state/*.json`(UTF-8, `os.replace` 재시도)으로 기록, WebView 우회 전송은 "없음"으로 응답(엔진은 직접 경로 유지), `net_diag`의 자바 탐침은 "java unavailable"로 보고
  - [x] 시험 5개(`ARTITRADE_PC/tests`) 통과: **Windows(windows-latest) 와 Ubuntu 모두 Python 3.11**, CI `artitrade-pc-host` (run 49122379124). 엔진이 새 폴더에서 기동→스냅샷 기록→종료, 두 번째 인스턴스는 거절(종료코드 2)
  - [x] 인코딩·잠금(§3-1, 3-2) 중 시험으로 확인한 것: 한글 JSON UTF-8 왕복, Windows 파일 잠금 기반 단일 실행. **미확인**: 엔진 안의 `open()` 인코딩 없는 39곳은 UTF-8 모드로 덮었을 뿐 한글 원장 읽기 시험은 아직 안 함(원장 필요)
  - [ ] **새 폴더의 오류 1건(예상된 것)**: `position_uid_v015_backfill → RollbackBlocked FRESH_EPOCH_WITNESS_UNVERIFIABLE`. 새 원장에는 에폭 마커가 없고, 마커 생성(`FreshEpochGateV106`)·증인 저장(`LedgerAntiRollbackV002`, SharedPreferences)은 **자바 쪽 코드**라 PC에 아직 없음. 오류를 가리거나 가짜 마커를 만들지 않음. → M6 전에 PC판 증인 저장소(§3-4) 필요. 폰에서 복사한 원장(에폭 마커 포함)으로 돌려 사라지는지 확인해야 함
  - [ ] **완료 기준 미충족**: 폰에서 복사한 원장으로 N시간 돌려 같은 시각 폰의 결정·체결 기록과 비교(일치율 표). **원장 파일이 필요함**(공개 저장소에 올리지 말고 세션에 직접 전달). 시세는 이 시험 환경에서 업비트 연결 "ok" 확인(키움은 키 없음·장외 "closed")
- [ ] **M2 경계 계층**: `callAttr` 약 40종을 PC 호출 계층(같은 이름·같은 입출력)으로 제공, 시그니처 시험
- [ ] **M3 화면 이식**: 공통 부품(색·카드·필·표) → 통합 대시보드 → 전략별 화면(스와핑, 마켓패닉, 코인 MA, 주식) → 보유·체결이력·매수대기 → 설정·백업·가져오기. 화면마다 골든 이미지 비교 통과
- [ ] **M4 애니메이션**: 목록 전부에 대해 곡선 값 대조 + 프레임 캡처 비교, 주사율 60/144Hz에서 지속 시간 동일
- [ ] **M5 시스템 통합**: 트레이·알림·자동 시작·절전 방지·단일 실행·DPAPI·백업·가져오기·로그
- [ ] **M6 원장 이전 리허설**: 폰 백업 → exe 가져오기 → 가드 통과 → 확정/보유/금고·월별 숫자가 폰과 일치(항목별 대조표)
- [ ] **M7 병행 운영 + 배포**: 폰과 PC를 며칠 동시에 PAPER로 돌려 결정·체결 일치율 확인 후, 오너가 폰을 끌 시점 결정. 설치·제거·롤백 시험, 24시간 연속 구동

## 5. 하지 않는 것
- 실주문 활성화, 벤더 코어 수정, 전략 규칙·숫자 변경, 키·비밀번호의 이전, 폰 기록 삭제.
- (§8로 대체) 폰 화면을 픽셀 단위로 복제하는 것. 기준은 "폰과 UI가 거의 비슷하되 PC 화면에 맞춘 배치"다. 색·카드·막대·표·애니메이션 언어와 정보 내용은 폰과 같게, 배치·크기만 PC에 맞게.

## 6. 세션 운영
- 세션명: `apk to exe`. 이 문서가 기준이고, 단계가 끝나면 이 문서의 체크박스와 측정값을 갱신한다(같은 커밋).
- 버전 번호는 숫자만(`next_version.py`). exe 산출물은 폰 APK 버전과 구분해 기록한다.
- 오너에게 보고할 때는 단계, 통과한 비교 숫자, 못 한 것을 짧게. 확인하지 못한 것은 확인하지 못했다고 쓴다.

## 7. M0 결과 (2026-12-13, 이 저장소에서 직접 측정; 도구는 `tools/artitrade/exe_m0/`)
### 7.1 §1 수치 정정 (자동 인벤토리 기준, 문자열 검색값 대체)
| 항목 | 계획서 §1 | M0 측정 |
|---|---|---|
| `android.*`·`com.chaquo.python`·`okhttp3` import | (없음) | 고유 88종, 사용 파일 40개 (`android.graphics` 10, `android.widget` 10, `android.app` 9, `android.os` 9, `android.view` 7 ...) |
| `callAttr` | "약 40종" | **고유 31종, 호출 39곳**(이름 고정 문자열, 변수 이름 호출 0곳). 파일별: `StrategyRuntimeBridge` 21, `LedgerAntiRollbackV002` 8, `UnifiedVisualActivity` 7, `UnifiedTradingService` 2, `DailyRecoveryV003` 1 |
| `View` 상속 클래스 | 29개 | 29개(일치). **`onDraw`가 있는 파일은 10개가 아니라 14개** |
| 애니메이션 | `ValueAnimator` 4, Decelerate 5 ... | 줄 단위 재측정: `ValueAnimator` 12, `animate()`(ViewPropertyAnimator) 11, `DecelerateInterpolator` 17, `PathInterpolator` 4, `TranslateAnimation` 2, `RippleDrawable` 1, `setDuration` 24. `OvershootInterpolator`는 **import만 있고 사용 0곳**. 파일: `UnifiedVisualActivity` 41, `ShortBoardUi` 23, `IntegratedBoardUi` 18, `HoldingsOverviewUi` 10, `StrategyBoardUi` 10, `PremiumUi` 5, `MainActivity` 5 |
| 타이머(`postDelayed`) | (없음) | 38곳(애니메이션이 아닌 지연 실행, M5에서 다룸) |
| Java 소스 | 21,572줄 | 67개 파일 21,572줄(일치) |
- **새로 확인한 경계: Python → Java 역호출 4개 모듈.** `ma_wait_v0770`, `link_status_v0760`, `web_transport_v0750`(`from java import jclass` + `Python.getPlatform().getApplication()`), `net_diag_v0720`(`java.net.URL` 직접 사용). 함수 안에서 import하므로 시험에서는 통과하지만 **실행하면 PC에서 실패**한다. → M2 경계 계층에 "역방향(Python→UI/네트워크)" 항목을 추가한다.
- Python이 `getModule`로 직접 부르는 모듈은 19개(`android_runtime_v078`, `ledger_import_v183`, `ledger_rollback_guard_v002`, `android_ledger_backup` ...).

### 7.2 Python 엔진 import 시험 (`import_test.py`, 모듈마다 새 인터프리터)
| 환경 | 결과 |
|---|---|
| CPython 3.13.18 + `requests 2.32.5`, `websockets 15.0.1`, `holidays` | 코어 경로 **없이**: 206/210 (실패 4개는 모두 "벤더 코어 모듈 없음": `android_live_bridge`, `at_close_store`, `projectgmo`) |
| 같은 환경, **벤더 코어 추출 후 경로 추가** | **210/210** (버전 접미사 198개 모두 통과) |
| CPython 3.11.18 (Chaquopy와 같은 버전) | **210/210** |
- 벤더 코어는 `extract_core.py`가 `StrategyRuntimeBridge.prepareCore`와 똑같이 풀어 해시를 확인: 코어 zip SHA-256 `b014a00f...` 일치, `android_live_bridge.py` SHA-256 `e9b35b0f...` 일치 → 코어는 수정하지 않았다. 파일 81개. 알아둘 점: `assets/live_bridge_v071/part_08.txt`는 자바가 읽는 8조각(00~07) 밖의 파일이라 **쓰이지 않음**(내용도 gzip이 아님).
- 벤더 코어 외부 의존: `requests`, `websockets`, `holidays` 3개뿐(Chaquopy `pip` 목록과 같음). `android`·`jnius` 모듈은 없음.
- **import 통과 ≠ 실행 통과.** PC에서 깨질 지점으로 따로 센 값: 인코딩 없이 쓰는 텍스트 파일 접근 39곳/25개 파일(`encoding_scan.py`; 벤더 코어 쪽 2곳), `os.replace` 50곳, `/proc` 읽기 7곳(`runtime_diag_v104`, `runtime_breadcrumb_v097`: 리눅스 전용, PC 대체 필요), `fcntl`·`msvcrt`·`os.fork` 0곳.
- 선택: **PC 엔진 Python은 3.11로 고정**(폰과 같은 버전, R36으로 결정). 3.13도 통과했으므로 추후 올릴 수 있음.

### 7.3 렌더 스파이크 (`render_spike.py`)
- 대상: 실제 그리기 코드 3개를 같은 수치로 이식 — `ShortBoardUi.SparkView`(Path·PathMeasure 구간·그라디언트 면·점선·둥근 선 끝), `ShortBoardUi.BarView`(둥근 사각형·가로 그라디언트), `HoldingsOverviewUi.Donut`(호·끝 모양 BUTT·가운데 숫자). 보간기는 안드로이드 `DecelerateInterpolator` 수식 `1-(1-t)^(2f)`로 4개 시점(0%, 25%, 50%, 100%).
- 후보 A = `skia-python 144.1`, 후보 B = `Qt 6.12.1 QPainter`. 캔버스 892×787 px, 밀도 2.625 **(가정, 폰 값 미확인)**, 글꼴은 이 컨테이너에 있는 DejaVu Sans(폰 글꼴 아님).
| 시점 | 진행값 | 평균 절대 차이(0~255) | 8 초과 픽셀 | 32 초과 픽셀 | 최대 차이 |
|---|---|---|---|---|---|
| 0% | 0.000 | 0.050 | 0.10 % | 0.03 % | 219 |
| 25% | 0.553 | 0.107 | 0.28 % | 0.09 % | 219 |
| 50% | 0.856 | 0.136 | 0.36 % | 0.11 % | 219 |
| 100% | 1.000 | 0.150 | 0.41 % | 0.12 % | 219 |
- 큰 차이(32 초과)의 위치(100% 시점 826픽셀): 도넛 가운데 숫자 글자 모양 221픽셀(글꼴 래스터화 차이), 도넛 호 가장자리 576픽셀(호 끝·틈의 안티앨리어싱). 선·면 그라디언트·막대는 사실상 일치(막대 구역 평균 차이 0.25, 선 그래프 구역 0.29).
- 프레임 시간(892×787, CPU 래스터, numpy 변환 포함): Skia 8.67 ms/프레임, Qt 2.88 ms/프레임. 60Hz 예산 16.7 ms 안이지만 144Hz 예산 6.9 ms는 **Skia CPU 방식이 초과** → GPU 또는 변경 영역만 다시 그리기 필요(미확인).
- 용량(Linux 휠 기준): `skia-python` 14.7 MB, `PySide6` 245 MB(Essentials, 패키징 때 불필요한 모듈 제외 필요, 미측정).
- 결과 이미지: `docs/artitrade/exe/m0_spike/side_skia_left_qt_right.png`(왼쪽 Skia, 오른쪽 Qt), `diff_x4_t100.png`(차이 4배 확대).
- **결론(잠정): 후보 A(Skia)를 1순위로 둔다 — 근거는 "안드로이드 그리기 엔진도 Skia"라는 구조뿐이고, 폰 화면과의 픽셀 차이는 측정하지 못했다.** 후보 간 평균 차이가 0.15/255 수준이라 "어느 쪽이 폰에 더 가까운가"는 후보끼리 비교로는 가를 수 없다. **폰 스크린샷(기준 이미지)이 와야 통과/폐기 판정이 된다.** 기준 이미지가 없는 채로 M3로 가지 않는다.
- 기준 이미지를 얻는 다른 길(미착수, 선택지): ① 오너 폰 스크린샷(가장 확실), ② Robolectric 네이티브 그래픽 모드로 JVM에서 실제 안드로이드 `Canvas` 코드를 돌려 PNG 생성(의존성 받기 필요, 이 환경에서 미시험). 에뮬레이터 CI 산출물(`ARTITRADE_EMULATOR_SCREEN_DATA_AUDIT`)은 앱이 안 떠서 런처 화면만 있어 **쓸 수 없음**.

### 7.4 확인 항목
| 항목 | 결과 | 상태 |
|---|---|---|
| 폰이 실제 쓰는 앱 | `unified` 플레이버(`com.artitrade.unified.s21dex`)의 런처는 `UnifiedVisualActivity` | 확인(소스) |
| `dashboard.html` | `MainActivity`만 `WebView`로 읽음. `unified` 플레이버의 런처가 아니므로 **지금 화면이 아님** → exe 이식 대상 아님(기본 플레이버 잔재) | 확인(소스). 폰 실사용은 미확인 |
| 글꼴 | 번들 글꼴 파일 0개. 코드는 `Typeface.create("sans-serif-medium", BOLD)` 28곳, `Typeface.BOLD` 105곳 등 **시스템 글꼴** | 폰 기종의 실제 글꼴 이름은 **미확인**(One UI는 기본 글꼴을 바꿀 수 있음) |
| 화면 크기·밀도 | 코드는 `density`, `dp`로만 계산. S21+ 값은 가정(2.625)일 뿐 | **미확인** |
| 키움 IP 제한 | 제3자 가이드: API 사용 PC의 IP를 포털(openapi.kiwoom.com)에 미리 등록, 한도 10개, IP가 바뀌면 토큰 발급 오류. 엔진은 `https://api.kiwoom.com` 사용 | **공식 문서 미확인** → 오너 포털 화면 확인 필요 |
| 업비트 IP 제한 | 제3자 자료: 주문·출금 API만 허용 IP 등록 필요, 시세 조회는 키 불필요. 엔진은 시세 조회 주소(`/v1/ticker`, `/orderbook`, `/candles`)만 사용 | 공식 문서 미확인. PAPER 시세 전용이면 영향 가능성 낮음(추정) |
| Bybit | `api.bybit.com` 호출 있음(숏 레그, R28) | 접속 제한은 미확인 |
| `HubServer` | 포트 8765, `127.0.0.1`에만 바인딩 | 확인(소스) → PC에서 외부 노출 없음 |

### 7.5 오너에게 확인할 결정 (규칙이 정하지 않은 것만)
1. **폰 스크린샷 + 글꼴·화면 정보**: 통합 대시보드 1장(+ 차트가 있는 전략 화면 1장), 설정 > 디스플레이의 글꼴 이름·화면 크기·해상도. 이게 있어야 M0의 렌더 판정이 끝남.
2. **키움 허용 IP**: 키움 포털에서 PC 공인 IP를 등록해야 하는지, 등록된 IP 목록이 있는지(미확인). PC의 인터넷 회선이 고정 IP인지.
3. **코드 서명**: 서명 없이 배포(SmartScreen 경고 감수) vs 서명서 구입.
4. **폰을 끌 시점**: M7(병행 운영) 결과를 본 뒤 결정(지금은 폰 유지).
5. **창 크기 정책**: 폰 비율 고정 창(정수 배율) vs 자유 크기. 권장은 폰 비율 고정(골든 비교가 가능).
- R36으로 내가 정한 것: PC 엔진 Python 3.11 고정, `dashboard.html` 제외, Python→Java 역호출 4개 모듈은 M2 범위에 추가.

### 7.6 M1 진입 판정
- M0 통과 못 한 칸: 폰 대비 픽셀 차이(기준 이미지 없음), 폰 글꼴·화면 크기. 계획서 규칙대로 **M1로 넘어가지 않는다.** 엔진(M1)은 화면 기술과 독립이라 기술적으로는 먼저 가능하지만, 오너 지시("기준 미통과 시 다음 단계 금지")를 따른다.

## 8. 오너 결정 (2026-12-13, 최신 기준 — 위 §2·§3·§5·§7.5와 충돌하면 이 절이 우선)
1. **화면은 PC 기준**: 폰 비율 고정 창이 아니라 **14인치 노트북**에 맞춘 레이아웃. 폰과 UI는 거의 비슷하게(색·카드 모양·그래프·애니메이션·정보 내용 동일), 배치·크기는 PC에 맞게. 창은 자유 크기.
2. **키움 IP**: 프로그램은 집에서 구동, 집 IP는 키움에 등록 완료 → 확인 항목 종료. (PC를 다른 곳에서 켜면 접속 실패 가능 — 사용 위치 고정 전제.)
3. **코드 서명: 한다. 직접 만든 키로 서명**(폰 APK 서명과 같은 방식, 신원 확인·구입 없음). 키는 CI 비밀값에 보관해 빌드 때 자동 서명, 인증서는 오너 노트북의 "신뢰할 수 있는 게시자"에 한 번 등록(경고 없이 실행되는지는 M5에서 확인). 다른 PC에서는 신뢰되지 않으나 노트북 한 대에서만 쓰므로 무관. (앞서 쓴 "인증서 발급에 신원 확인 필요"는 공인 인증기관 배포용 얘기라 이 경우에 틀림 — 정정.)
4. **폰 종료**: exe가 완성돼 M7 병행 운영을 통과한 뒤.
5. M3 완료 기준 변경: 폰 스크린샷 픽셀 비교 → **PC 화면 캡처 검토(14인치 기준 1280×720·1536×864, 배율 100/125/150%) + 폰과 같은 정보·같은 색·같은 애니메이션 곡선 값**. 애니메이션 곡선 값 대조(M4)는 그대로 유지.

## 9. 진행 현황 (2026-12-13 밤, exe 0.1.0)
- **exe 0.1.0 빌드·서명 성공**: CI `artitrade-pc-exe` run 49125196568 (windows-latest, Python 3.11, PyInstaller 폴더형). 시험 15개 통과 → **동결된 exe 자체 시험(엔진이 실주문 꺼진 채 기동·스냅샷·종료)** 통과 → 실제 Windows 화면 플러그인으로 데모 화면 3장 캡처(맑은 고딕 글자 정상) → 자체 서명(지문 `27E09DD6E59B8F787ACC7E57BB1BE45909F3B15B`, 서명 상태 UnknownError = 공인 CA가 아니라서 예상값, 신뢰 등록 뒤 확인은 M5) → 산출물 `ARTITRADE_PC_WIN64`(zip 51 MB). 릴리스 게시는 토큰 권한 403이라 못 함(산출물로 전달).
- **화면(M3 일부, PC 14인치 기준 반응형)**: 홈(합계·확정/보유/금고·추세선·전략 타일), 보유(도넛+카드), 전략 페이지 6개(스와핑·마켓패닉·코인 MA·수급매매·종가베팅·주식 MA, +마켓트렌드(주식)), 체결이력, 일별수익, 오류, 설정(원장 가져오기·전체 원장 백업 버튼은 엔진 코드 그대로 연결, **실제 파일로 시험 안 함**). 폰의 색·카드·막대·도넛·추세선, 시간 기반 애니메이션(Decelerate/PathInterpolator 식 값 시험 통과) 포함.
- **미완(솔직히)**: ① 실제 원장으로 본 적 없음 — 화면 숫자는 합성 데모 데이터로만 확인(폰 계산 방식 이식, 단위 시험 있음). ② 폰 화면의 나머지(연구·점수·AI 분석·거래 근거 상세·정책이력·강제매도·즉시매수·수급 진단·표 열 설정·메뉴·토스트 등 `UnifiedVisualActivity` 10,112줄 중 대부분) 미이식. ③ 키·비밀번호 저장(DPAPI), 트레이·알림·자동 시작·절전 방지(M5) 미구현 → 지금은 **키움 키 입력 불가라 주식 시세·수급 신호는 안 들어옴**, 업비트 시세는 키 없이 동작. ④ 새 폴더의 에폭 증인 오류(M1)와 PC판 증인 저장소 미구현 → 폰 원장 가져오기 시험(M6) 전에는 원장 이전 불가로 간주. ⑤ 24시간 구동, 병행 운영 일치율(M7) 미시험.

## 10. 진행 현황 (2026-12-14 새벽, exe 0.3.0)
- **M2 경계 계층 완료(시험 통과)**: 폰 자바가 부르던 `callAttr` 고유 31종 중 30종이 엔진 모듈에 실제로 존재함을 시험으로 확인(나머지 `insert`는 `sys.path.insert`). `ARTITRADE_PC/artitrade_pc/bridge.py`가 `StrategyRuntimeBridge`/서비스 처리기 대신(`snapshot`, `hub_records_ui`, `manual_paper_sell`, `strategy_pause_v0730`, `gmo_immediate_buy_v145`, 계좌설정 `apply`, 내보내기 `make_bundle`). `setLive(true)`는 폰과 같이 거절.
- **원장 보호장치 PC 이식(M1/M6 핵심)**: `guard.py` = `FreshEpochGateV106` + `LedgerAntiRollbackV002.verify/block` 순서·메시지 그대로(증인 2개는 `pc_state/prefs/*.json`, 디스크 증인·에폭 마커·롤백 검사·일회성 이전 모듈은 폰의 파이썬 그대로). 새 설치는 "새 원장으로 시작 / 원장 가져오기" 선택 전에는 엔진이 시작되지 않고, 보호장치가 거절하면 엔진도 주문도 없음(우회 없음). 30초마다 재검증.
- **합성 원장으로 이전 리허설 통과(시험)**: 새 설치 → 새 원장 시작 → 전체 원장 백업(`make_bundle ledger`) → 다른 PC 폴더에 `ledger_import_v183`(수정 없음)로 가져오기 → 증인 초기화 → 에폭 id 동일·보호장치 통과. **실제 폰 원장으로는 아직 안 함.**
- **화면 추가(M3)**: 매수대기(사유 표시, R30), 시장 점수, 연결·시세, 분석(`AnalysisV0990` 이식: 제안·시간대/시간봉/점수구간/BTC 표), 일별수익(달력·월별·요일별), 계좌 설정(시드·최대보유, 검증 후 엔진 적용), 거래 상세(사유 설명 39개 규칙 그대로, 원본 코드·원본 행), 강제매도(스와핑·마켓패닉 전량만), 전략 운영 정지/재개, 즉시매수(수급매매), API 키 입력(Windows DPAPI 암호화 저장, 평문 저장 안 함), 오류 ZIP·연구 자료 ZIP(엔진 `make_bundle`).
- **고친 결함**: 화면 갱신 때 기존 위젯을 지우는 코드가 두 번째 갱신에서 `AttributeError`로 멈추던 오류(0.1.0·0.2.0 빌드에 있었음) → 공통 함수로 교체, 반복 갱신 회귀 시험 추가.
- **시험**: 39개(엔진 호스트·보호장치·브리지·화면·분석·일별·내보내기·이전 리허설). Windows CI에서 DPAPI 암호화 왕복 포함.
- **여전히 미이식/미확인**: 연구(Research)·점수 상세·AI 분석 화면, MA 진입 관찰·마켓트렌드 감시 목록, 정책이력, 표 열 설정·정렬 메뉴, 알림 토스트, 트레이·자동 시작·절전 방지(M5), 24시간 구동(M7), **실제 폰 원장으로 본 화면 숫자 대조(M6)**.

