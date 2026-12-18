# ARTITRADE APK → PC exe 인수인계서 (2026-12-14, 이번 세션 요약)

ARTITRADE 자동매매 앱(PAPER 전용)을 PC용 exe로 옮기는 작업. 기준 계획서: `APK_TO_EXE_PLAN_20261213.md`(§7~10에 측정값), 이전 인수인계서: `HANDOFF_APK_TO_EXE_20261213.md`. 이 문서는 **이번 세션에서 한 일, 지금 상태, 다음 할 일**만 적는다.

## 0-a. 꼭 먼저 알 것: 같은 브랜치에 오너 쪽 다른 세션이 동시에 작업 중
- 이번 세션 막바지에 `claude/exe-m0-spike`에 **다른 세션(커밋 작성자 OHM1121, 버전 0.3.27→0.3.29)의 커밋 12개가 먼저 올라와 있었다**: PC 엔진 RPC(`engine_rpc.py`), 코인 MA 5분 정리(`coin_ma_5m_purge_v0321.py`), Windows 이벤트 루프 정책, 시장 상태(휴장/일시휴장) 분류, 폰 엔진 수정(coin/ma 책 게이트, 키움 WS 핑 타임아웃, 스와핑·GMO 작업지시 20261217), 화면(전략 보드 하위 탭 `_set_subtab`, 페이지 전환 `fade_in`, 풍부한 애니메이션 f680ab0)이 들어 있다. 문서 `USER_STANDING_RULES.md`에 R40(복사 가능한 보고 블록) 등 새 규칙도 생겼으니 **먼저 읽을 것**.
- 병합 때 충돌한 5개 파일(`feature_strategy_board.py`, `feature_system.py`, `main_window.py`, `strategy_board_pages.py`, `tests/test_m3_screens.py`)은 **그쪽 버전을 채택**했다. 따라서 이번 세션이 만든 `HomeBoardPage/HoldingsBoardPage`, `feature_system.py`(트레이·토스트·자동시작·일일백업 연결), `motion_effects.py` 연결은 **연결이 빠진 상태**다(파일 `motion_effects.py`와 그 시험은 남아 있으나 `main_window`에 연결 안 됨). 다음 세션은 그쪽 화면 구조를 기준으로 필요한 것만 다시 얹을 것(중복 구현 금지).
- 시험 `ARTITRADE_PC/tests`는 이제 131개(그쪽 `test_resting_tp_and_force_sell.py`, `test_live_mirror.py` 포함) 전부 통과(병합 직후 확인). 주의: 로컬에 `python pcbuild/prepare.py`를 돌리면 `ARTITRADE_PC/engine`·`assets`(복사본, gitignore)가 생기고 `paths.engine_python_dir()`가 그걸 우선해서 **최신 엔진을 가려 시험이 실패**한다 — 시험 전에 지울 것.

## 0. 한 줄 상태
- 브랜치 `claude/exe-m0-spike`(저장소 `OHM1121/RESALE_ALPHA`). 최신 빌드 exe **0.3.2**(서명, 단일 exe, Windows CI 시험 통과). 폰 화면의 대부분이 PC로 옮겨졌고 **실제 폰 원장으로는 한 번도 안 돌려 봤다.**
- 오너 상태: 매우 화가 나 있음(욕설). 이유의 대부분은 **exe를 못 받은 것**. 아래 §1을 먼저 읽을 것.

## 1. exe 전달 방법 (오너가 가장 화낸 부분, 반드시 지킬 것)
- Claude 채팅은 `.exe` 첨부에 다운로드 아이콘을 안 만든다. **플랫폼 정책**이다(도구 문서 `files.d.ts`: 앱에서 저장 불가 형식 = `.exe`, `.js`, `.bat` 같은 프로그램·스크립트. 다운로드 허용 확장자에 `exe`, `msi` 없음, `zip` 있음). 우회(확장자 바꾸기) 금지.
- 따라서 매번 **둘 다** 준다: ① `SendUserFile`로 **exe 하나만 든 zip**(`ARTITRADE_PC_<버전>_exe_in_zip.zip`, 마우스를 올리면 아이콘이 뜬다) ② GitHub 직접 링크 `https://github.com/OHM1121/RESALE_ALPHA/raw/pc-exe-releases/ARTITRADE_PC_<버전>.exe` (공개 저장소, 고아 브랜치 `pc-exe-releases`, 푸시는 `git push -f`로 최신만 유지). 링크는 폰 브라우저에서 이미 받아졌다고 확인됨.
- 오너는 "링크 싫다 / zip 싫다 / 채팅에 exe로"를 번갈아 말했지만 **받을 수 있는 건 위 둘뿐**이다. 설명은 한 번만 짧게, 파일을 먼저 보낼 것.
- CI 산출물 받기: `gh api repos/OHM1121/RESALE_ALPHA/actions/artifacts/<id>/zip`(런의 `artifacts`에서 `ARTITRADE_PC_WIN64`, `ARTITRADE_PC_SCREENSHOTS`). 릴리스 게시는 토큰 권한 403이라 못 함(워크플로 step은 continue-on-error).

## 2. 오너가 정한 것 (다시 묻지 말 것, R36)
- 화면은 **PC 기준, 14인치 노트북**. 폰과 UI·색·카드·애니메이션은 거의 같게, 배치만 PC에 맞게. 창 크기 자유. 폰 스크린샷 픽셀 비교는 기준에서 제외.
- 코드 서명: **한다(직접 만든 인증서, 신원 확인·구입 없음)**. 지문 `27E09DD6E59B8F787ACC7E57BB1BE45909F3B15B`(Actions 캐시 `artitrade-pc-signer-v1`에 보관, 캐시가 사라지면 지문이 바뀐다 — 바뀌면 오너에게 한 줄로 알릴 것). 서명 상태는 UnknownError가 정상(공인 CA 아님).
- 키움 허용 IP: 집에서 구동, 등록 완료. 폰 종료는 exe 완성 + 병행 운영(M7) 통과 후.
- 단일 exe로 줄 것(zip 설치형 아님). **맨 위 "PAPER · 실주문 꺼짐" 표시는 제거**(이미 반영). 실주문은 계속 꺼 둠(R28): 브리지가 `set_live(true)`를 거절하고 모니터가 켜진 플래그를 강제로 끈다.
- 질문은 최종 작업 전에 한 번에만. 오너가 "병렬로 해"라고 하면 서브에이전트(fork) 사용 가능.

## 3. 만든 것 (`ARTITRADE_PC/`)
- 엔진은 폰 것 **수정 없이** 실행: `artitrade_pc/host.py`(기동·보호장치·재검증), `core.py`(벽돌 같은 벤더 코어를 자바와 똑같이 풀고 SHA-256 검증), `shims.py`(파이썬→자바 역호출 4곳 대체), `bridge.py`(`callAttr` 31종 중 30종 연결, 1종은 `sys.path.insert`), `guard.py`(FreshEpochGate + LedgerAntiRollback 이식), `importer.py`(원장 가져오기는 **다음 시작 때 엔진이 열기 전에** 실행), `secrets_store.py`(Windows DPAPI), `model.py`/`analysis.py`/`reasons.py`(폰 계산·사유 39규칙 이식), `hub.py`(엔진 폴링 스레드, `overlays`로 시세 겹치기).
- 화면 `artitrade_pc/ui/`: `pages.py`(기본 페이지), `features.py`(기능 모듈 등록: `strategy_board, research, history, shorts, system`), 각 `feature_*.py`가 `win.add_page / replace_page / add_topbar_button`로 화면을 붙인다. 위젯 `widgets.py`, 곡선·시간기반 애니메이션 `motion.py`, 효과 `motion_effects.py`(탭 누름 0.975·0.91 85/155ms, 페이지 진입 12블록 26ms 간격 220ms, 설정 슬라이드 220ms), 테마 `theme.py`(대화상자·입력창 전부 어둡게 — 오너 화면에서 새 설치 대화상자 글자가 안 보였음, 회귀 시험 있음).
- 빌드: `.github/workflows/artitrade-pc-exe.yml`(windows-latest, Python 3.11, PyInstaller onefile `ARTITRADE_PC/ARTITRADE.spec`, `pcbuild/prepare.py`가 엔진·코어 파트를 그대로 복사). 단계: 시험 → 동결 exe 자체시험(`--selftest`: 엔진 기동 + **엔진·코어 모듈 275개 전부 import**) → 데모 화면 캡처 → 서명 → 산출물. 버전은 `artitrade_pc/__init__.py`(`PC_HOST_VERSION`). 저장소 `.gitignore`가 `**/build/`를 막으므로 폴더명은 `pcbuild`.
- 시험 74개 이상(`ARTITRADE_PC/tests`), 실행: 가상환경에 `requests==2.32.5 websockets==15.0.1 holidays PySide6-Essentials`(Python 3.11, **numpy 없이**) 설치 후 `cd ARTITRADE_PC && python -m unittest discover -s tests`. 화면 시험은 `QT_QPA_PLATFORM=offscreen`. 일부 시험은 오래 걸림(백그라운드로 돌릴 것).
- 점검 도구: `tools/artitrade/exe_m0/`(의존 인벤토리·import 시험·렌더 스파이크), `docs/artitrade/exe/java_to_pc_map.json`(자바 클래스 67/67 → PC 대응 또는 N/A 사유) + `tests/test_parity_gate.py`(누락 시 실패), 폰 화면 항목은 `docs/artitrade/exe/parity_*.md`(shorts만 완료).

## 4. Windows에서만 드러난 결함 (이미 고침, 반복 주의)
1. 화면 갱신 때 레이아웃 항목에서 `widget()`을 두 번 부르면 `None` → 공통 `clear_layout()` 사용.
2. 엔진이 SQLite를 열어 둔 채로는 폴더 이름 변경 불가(WinError 32) → 원장 가져오기는 재시작 후 엔진 시작 전에.
3. 주기 재검증(30초) 중에 일회성 이전 모듈(`legacy_purge_v012` 등)을 돌리면 열린 파일 삭제 실패 → 이전 모듈은 **시작 전에만**(`guard.verify(migrations=True/False)`).
4. 시험 임시폴더 정리는 `ignore_cleanup_errors=True`.
5. PySide6에서 `QGraphicsEffect.sourcePixmap(..., PadMode)`는 크래시 → 기본 인자만.
6. 오프스크린 화면 캡처는 한글 글꼴이 없어 네모로 나옴 → CI 캡처는 실제 Windows 플랫폼 플러그인 사용.

## 5. 진행 현황 (이번 세션 끝 시점)
- 완료·시험: 엔진 호스트, 보호장치(새 설치 → "새 원장 시작/가져오기" 선택 전엔 엔진 안 켜짐), 합성 원장 이전 리허설(백업→가져오기→보호장치 통과), 계좌 설정, 강제매도, 전략 정지·재개, 즉시매수, 거래 상세(사유 설명), 오류 ZIP·연구 ZIP·전체 원장 백업, 일별수익(달력·월별·요일별), 분석 탭, 전략 보드(전략 페이지 교체: 결과·추세선·시간봉 카드·패턴·보유 카드), 가상 숏 보드·MA 관찰·트렌드 감시, 연구/점수/AI/체결이력/정책이력/시스템 모듈(아래 ⚠).
- ⚠ **병렬 작업자(fork) 4명이 사용 한도(주간 한도)로 중단**되어 마무리 못 함. 만든 코드는 저장소에 합쳐 있으나 **자바 원본과의 줄 단위 대조·parity 문서·전용 시험이 비어 있음**: 연구(`feature_research.py` + 미커밋분은 `test_f_research.py`로 일부 회수), 체결이력(`feature_history.py`), 시스템(`system_*.py`는 **시험 없음**, `feature_system.py`는 내가 연결 — 트레이·토스트·자동 시작·절전 방지·일일 백업·헬스·오류 화면·시작 진행 띠), 홈/보유 보드(`strategy_board_pages.py`에 HomeBoardPage/HoldingsBoardPage 추가분 회수). 이 부분은 **"있음"이 아니라 "미검증"으로 취급**할 것.
- 임시 작업 폴더 `.claude/worktrees/agent-*`(`.gitignore`됨)에 중단된 fork 흔적이 있다. 쓸모없으면 `git worktree remove --force`로 정리, 이어가려면 `SendMessage`(한도 해제 후, 한도 문구상 12/17 22:00 UTC 이후).

## 6. 아직 안 된 것 (우선순위 순)
1. **실제 폰 원장 이전·대조(M6)**: 원장 백업 ZIP 파트가 필요하다(공개 저장소에 올리지 말 것, 이 세션에 직접 받기). 가져온 뒤 확정/보유/금고/월별 숫자를 폰과 항목별 대조, 새 폴더에서 나던 `FRESH_EPOCH_WITNESS_UNVERIFIABLE`이 사라지는지.
2. 위 ⚠ 영역 자바 대조 완성: 연구(`renderResearch` 등), 체결이력(`renderList`, 증거 줄, 열 설정/정렬/필터), 정책이력, 시스템(UnifiedTradingService 모든 메서드, 설정 서랍 항목별), 홈(접기 필, 승률 막대), 보유 도넛. 각 영역 `parity_*.md` + `test_f_*.py` 작성, `java_to_pc_map.json` 갱신.
3. 키 입력(DPAPI) 뒤 **주식 시세·수급 신호 실사용 확인**(키움 키 없으면 주식은 안 들어옴), 업비트 시세는 키 없이 동작.
4. M4 애니메이션 프레임 캡처 비교, 144Hz에서 지속시간 동일 확인(곡선 값 시험은 통과).
5. M5 나머지: 트레이/토스트 실제 Windows 확인, 자동 시작, 절전 방지(코드는 있으나 Windows 실기 미확인), 서명 신뢰 후 경고 여부.
6. M7: 24시간 연속, 폰과 병행 운영 일치율, 설치·제거·롤백.
7. (오너가 물음) "웹 UI를 exe로": 비교한 적 없음. 지금 구조는 Qt로 직접 그리기. 전환 시 화면 전부 재작성(엔진·보호장치·시험은 재사용) — 오너가 원하면 비용 산정.

## 7. 오너 응대 규칙 (이번 세션에서 배운 것)
- 길게 설명·선택지 나열 금지. **요청한 파일을 먼저 보낸다**, 설명은 그 뒤 두세 줄.
- 오너가 보이는 화면(대화상자·버튼 글자)은 반드시 **캡처로 확인**하고 말한다(이번에 안 해서 안 보이는 글자를 배포함). "확인 못 한 것"은 그대로 적는다.
- 욕설에는 방어하지 말고 사실만. 이유를 물으면 근거(문서·코드)를 한 줄로.
- 숫자 단위(R24), 마켓패닉은 한 전략, 교체된 전략(마켓트렌드 코인·기준봉·판단점수) 미표시, 코인 숏은 대시보드에 안 띄움(R37).
- 푸시는 일반 푸시만(강제 푸시는 자동 분류기가 막음; 예외는 `pc-exe-releases` 고아 브랜치처럼 새로 만든 전용 브랜치 — 이번엔 통과함). 커밋 메시지 끝에 Co-Authored-By + Claude-Session 줄.

## 8. 바로 쓸 명령
- 시험: `cd ARTITRADE_PC && PYTHONDONTWRITEBYTECODE=1 <venv>/bin/python -m unittest discover -s tests`
- 앱(데모): `QT_QPA_PLATFORM=offscreen python -X utf8 -m artitrade_pc.app --demo <records.json> --shot out.png --page home` (합성 데이터 `tests/demo_records.py <out.json>`, 화면에 DEMO 표시)
- 엔진만(화면 없이): `python -m artitrade_pc.host --fresh-start --seconds 20` (`ARTITRADE_PC_HOME`로 데이터 폴더 지정, 기본 `%APPDATA%\ARTITRADE`)
- 빌드 감시: 푸시하면 `artitrade-pc-exe` 워크플로가 돈다(약 5~7분). 끝난 런의 산출물을 받아 zip으로 감싸 오너에게.
