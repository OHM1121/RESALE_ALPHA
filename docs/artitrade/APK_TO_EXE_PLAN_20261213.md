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
| 10 | 해상도·배율 | `dp` 단위 + `density`. PC는 모니터 배율 100/125/150%, 창 크기 변경. 폰은 폭 `screenWidthDp` 기준 레이아웃 | 폰 비율 기준 프레임을 두고 정수 배율로 확대. 창 크기·배율 3종에서 골든 비교 |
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

- [ ] **M0 조사·스파이크 (코드 변경 없음)**
  - [ ] 안드로이드 의존 인벤토리 자동 생성: `import android.*` 목록, `callAttr` 목록, 애니메이션 목록(각 줄 번호)
  - [ ] PC CPython에서 198개 모듈 `import` 시험 결과표, 벤더 코어 의존 확인
  - [ ] 렌더 후보 2개로 대표 화면 1개(차트 포함)를 그려 폰 스크린샷과 픽셀 차이 측정 → 기술 선택(이 문서에 결과 기록)
  - [ ] 폰 글꼴·화면 크기 확인, `dashboard.html` 사용 여부, 키움·업비트 IP 제한 확인
  - [ ] 오너에게 확인할 결정 목록 확정(서명, 폰 종료 시점, 창 크기 정책)
- [ ] **M1 엔진 PC 구동(화면 없이)**: 폰에서 복사한 원장으로 PAPER 엔진을 N시간 돌려, 같은 시각 폰의 결정·체결 기록과 비교(일치율 표)
- [ ] **M2 경계 계층**: `callAttr` 약 40종을 PC 호출 계층(같은 이름·같은 입출력)으로 제공, 시그니처 시험
- [ ] **M3 화면 이식**: 공통 부품(색·카드·필·표) → 통합 대시보드 → 전략별 화면(스와핑, 마켓패닉, 코인 MA, 주식) → 보유·체결이력·매수대기 → 설정·백업·가져오기. 화면마다 골든 이미지 비교 통과
- [ ] **M4 애니메이션**: 목록 전부에 대해 곡선 값 대조 + 프레임 캡처 비교, 주사율 60/144Hz에서 지속 시간 동일
- [ ] **M5 시스템 통합**: 트레이·알림·자동 시작·절전 방지·단일 실행·DPAPI·백업·가져오기·로그
- [ ] **M6 원장 이전 리허설**: 폰 백업 → exe 가져오기 → 가드 통과 → 확정/보유/금고·월별 숫자가 폰과 일치(항목별 대조표)
- [ ] **M7 병행 운영 + 배포**: 폰과 PC를 며칠 동시에 PAPER로 돌려 결정·체결 일치율 확인 후, 오너가 폰을 끌 시점 결정. 설치·제거·롤백 시험, 24시간 연속 구동

## 5. 하지 않는 것
- 실주문 활성화, 벤더 코어 수정, 전략 규칙·숫자 변경, 키·비밀번호의 이전, 폰 기록 삭제.
- 화면을 "비슷하게" 만드는 것. 골든 이미지 비교를 통과하지 못하면 그 화면은 끝난 것이 아니다.

## 6. 세션 운영
- 세션명: `apk to exe`. 이 문서가 기준이고, 단계가 끝나면 이 문서의 체크박스와 측정값을 갱신한다(같은 커밋).
- 버전 번호는 숫자만(`next_version.py`). exe 산출물은 폰 APK 버전과 구분해 기록한다.
- 오너에게 보고할 때는 단계, 통과한 비교 숫자, 못 한 것을 짧게. 확인하지 못한 것은 확인하지 못했다고 쓴다.
