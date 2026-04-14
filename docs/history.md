# History — see-through 작업 맥락 문서

> **문서 역할**: Claude 개발 세션 + SSAFY 팀 제품 개발의 영구 작업 이력.
> 컨텍스트 컴팩션·세션 재시작 시 맥락 복원용.

---

## 현재 상태 요약

- **현재 Phase**: Phase 1 — 스캐폴딩 검증 (착수 대기)
- **직전 완료**: Phase 0 (2026-04-13) — Advanced Harness v1.7.0 적용 + 문서 v2 재구조화 (2026-04-14)
- **다음 단계**: 3개 스택(api/csi/esp-node) 빌드·기동 검증 → dashboard/ 스캐폴딩

---

## 프로젝트 기본 정보

| 항목 | 내용 |
|---|---|
| 프로젝트명 | see-through (SSAFY 코드 `S14P31A206`) |
| 참조 오픈소스 | RuView (필요 시 별도 디렉토리로 가져옴) |
| 핵심 목표 | **주거용 재난 대응 플랫폼** — 카메라 없이 공간의 전파 지문을 읽어 화재 시 방별 재실자 단서 제공 |
| MVP 이벤트 | 화재 단일 시나리오 |
| 1차 사용자 | 소방관 |
| 메인 출력 | 방별 `clear / not_clear / unknown` + Layer A/B/E |
| 팀 구성 | 6명 (임베디드 2 / Java 2 / Python·AI 2) |
| 기술 스택 | Spring Boot + FastAPI + ESP-IDF(C) + React+Vite+PWA+Three.js |

---

## 2026-04-14 — 문서 v2 재구조화 + 4문서 병합

### 변경 요약

| 항목 | 전 | 후 |
|---|---|---|
| 디렉토리 구조 | `docs/projects/see-through/{planning,progress,archive}` 중첩 | `docs/{01~05, archive/}` 평탄화 |
| 4문서 체제 | 하네스 4문서(`docs/`) + SSAFY 4문서(`planning/00-프로젝트-관리/`) 병행 | **단일 병합** — `docs/{plan,task,history,checklist}.md` |
| v2 suffix | `PRD_v2.md`, `STRATEGY_RESET_v2.md`, `phase3-4~6-v2.md` | suffix 제거 (PRD.md, STRATEGY_RESET.md, 02-설계/*) |
| v1 아카이브 | `docs/projects/see-through/archive/` + `docs/see-through-v2-drafts/` | `docs/archive/projects-see-through-v1/` + `docs/archive/see-through-v2-drafts/` |
| 브랜치 | `prototype/front-prototype` (컨벤션 위반) | `chore/setup-v2-docs-S14P31A206` |

### 핵심 승격 매핑

- `planning/BOUNDARY.md`, `STRATEGY_RESET_v2.md`, `SERVICE_VALUE_REVIEW.md`, `RF_STRUCTURAL_PRIOR.md`, `ISSUE.md` → `docs/01-기획/`
- `planning/01-기획/{PRD_v2, 사용자-스토리, 경쟁-분석, 팀-회의-안건서, 소방-인터뷰-질문지}.md` → `docs/01-기획/`
- `planning/02-설계/{README, 기능-명세서, 아키텍처}.md` + `progress/phase3-4~6-v2.md` → `docs/02-설계/`
- `progress/phase4-1/4-3/4-4.md` → `docs/03-개발/{개발-컨벤션, 환경-설정, ESP32-PoC}.md`
- `progress/phase5-1/5-2.md` → `docs/04-테스트/{테스트-계획서, 테스트-케이스}.md`
- `progress/phase5-3/5-4.md` → `docs/05-배포-운영/{배포-가이드, 운영-매뉴얼}.md`
- `progress/decisions.md`, `hardware-purchase-list.md` → `docs/` 최상위

### task_1~6 병합

SSAFY `00-프로젝트-관리/` 4문서 내용을 `docs/plan.md`에 Phase 3~8로 흡수하며 v2 정렬:

| 이전 | 이후 | v2 조정 |
|---|---|---|
| Task 1 (Restricted Room Integrity Monitoring) | Phase 3 | 주력 서비스 → 주거용 재난 대응 플랫폼 / KPI → room verdict + Layer A/B/E + P1~P7 |
| Task 2 (CSI 수집 파이프라인) | Phase 4 | baseline 72h 집중 학습 + 5분/30초 샘플링 |
| Task 3 (핵심 탐지 엔진) | Phase 5 | 출력 → clear/not_clear/unknown, BPM·person_id·triage 제거 |
| Task 4 (설명력·센서 융합) | Phase 6 | alert taxonomy 3상태, Layer A/B/E 표현 |
| Task 5 (시연·운영 안정화) | Phase 7 | 시연 톤 → 재난 대응 보조, 화재 시나리오 E2E |
| Task 6 (RF Structural Prior) | Phase 8 | stretch 연구축으로 유지 |

### mojibake 정리 (2026-04-13)

EUC-KR↔UTF-8 인코딩 손상 파일 7개 정리 (정식본 5 + archive 2):
- `01-기획/ISSUE.md`, `SERVICE_VALUE_REVIEW.md`, `01-기획/{경쟁-분석, 사용자-스토리, 팀-회의-안건서}.md` — v2-drafts 기반 전면 교체
- `archive/.../STRATEGY_RESET.md`, `archive/.../PRD.md` — supersede 배너 + v1 당시 정의 요약본으로 재작성

### 브로큰 링크 수정

- `progress/README.md:59` `planning_plan.md` → 실제 경로
- `planning/ISSUE.md` 대부분 참조가 삭제된 v1 파일 가리킴 → v2 공식 기준 6종 링크로 재정렬

---

## 2026-04-13 — Phase 0: Advanced Harness v1.7.0 적용

### 적용 결정 사항

| 결정 | 선택 | 근거 |
|---|---|---|
| 디렉토리명 | `api/csi/esp-node/dashboard` (옵션 C) | 기획 문서 용어와 일치 |
| 4문서 운영 | 초기 A안(병행) → 2026-04-14 단일 병합으로 통합 | SSAFY 팀 공유 문서 보존 |
| 프론트엔드 스킬 | 전략 β — 2개 분리 신설 | 재사용성·역전파 가치 |
| 스킬 생성 타이밍 | T3 — 스켈레톤 선제 | 실사용 후 보강 |

### 적용 산출물 (타깃)

- `.claude/` 전체 (26 skills / 29 agents / 7 hooks / 11 commands)
- `api/` Spring Boot 베이스 / `csi/` FastAPI 베이스 / `esp-node/` ESP-IDF 베이스
- `CLAUDE.md` (복합 스택 + 4문서 병행 명시 → 2026-04-14 병합으로 갱신 필요)
- `docs/{plan,task,history,checklist}.md` 초기화

### 하네스 역전파 (Claude-Harness 레포)

- `react-vite-pwa-guidelines` SKILL 신설 (T3, ~340줄)
- `threejs-realtime-guidelines` SKILL 신설 (T3, ~360줄)
- `skill-rules.json` v1.3 → v1.4
- `skills/README.md` 24 → 26

### pathPattern 조정

- `nextjs-frontend-guidelines` → `_disabled_no_nextjs_in_this_project_/**` (Vite 사용)
- `pytest-backend-testing` → `csi/tests/**`
- `vercel-react-best-practices` → `dashboard/src/**/*.tsx`
- `spring-boot-guidelines` → `api/src/main/**/*.java`
- `embedded-c-guidelines` → `esp-node/**/*.c`

---

## 중요 결정 사항

| 결정 | 날짜 |
|---|---|
| 디렉토리명 옵션 C (api/csi/esp-node/dashboard) | 2026-04-13 |
| Next.js App Router 미사용, Vite + React Router v6 사용 | 2026-04-13 |
| RuView는 필요 시 별도 디렉토리로 clone | 2026-04-13 |
| 신규 스킬 2개 T3 스켈레톤 | 2026-04-13 |
| 제품 정체성 → 주거용 재난 대응 플랫폼 (화재 MVP) | 2026-04-13 (D10~D20) |
| 4문서 체제 단일 병합 (SSAFY task_1~6 흡수) | 2026-04-14 |
| v2 suffix 제거 + 문서 구조 평탄화 | 2026-04-14 |
| 브랜치명 `chore/setup-v2-docs-S14P31A206` | 2026-04-14 |
| 커밋 메시지: Conventional Commits(`type(scope):`) 유지 | 2026-04-14 |

---

## SSAFY 기획 단계 진행 상황 (참고)

| 단계 | 진행 | 승격 대상 |
|---|---|---|
| Phase 1 (기술 검증) | 완료 | archive (참조만) |
| Phase 2-1~3 (기능범위·PRD·시연환경) | 완료 | archive (승격본 01-기획/) |
| Phase 3-1~3 (기술스택·통신·사용자스토리) | 완료 | archive (일부 01-기획/ 흡수) |
| Phase 3-4~6 v2 (화면·API·데이터) | 완료 | 승격 → `02-설계/` |
| Phase 3-7 (경쟁분석) | 완료 | archive (승격본 01-기획/경쟁-분석.md) |
| Phase 4-1 (컨벤션) | 완료 | 승격 → `03-개발/개발-컨벤션.md` |
| Phase 4-3 (환경설정) | 진행중 | 승격 → `03-개발/환경-설정.md` |
| Phase 4-4 (ESP32 PoC) | 완료 | 승격 → `03-개발/ESP32-PoC.md` |
| Phase 5-1~4 (테스트·배포·운영) | 문서 완료 | 승격 → `04-테스트/`, `05-배포-운영/` |

---

## 다음 세션에서 이어갈 작업

### Phase 1 — 스캐폴딩 검증

1. `api/` Gradle 빌드 (Java 21 환경 확인)
2. `csi/` uv 환경 + uvicorn 기동
3. `esp-node/` cmake 빌드 (ESP-IDF 환경 필요)
4. api ↔ csi REST 호출 PoC 1건
5. 결과를 `docs/03-개발/환경-설정.md`에 사람이 직접 동기화

### 잠재 이슈

- ESP-IDF 환경 미설치 시 `esp-node/` 빌드 불가 → 팀 환경 확인 필요
- Java 21 미설치 가능성 → SSAFY 환경 기본 자바 버전 확인
- MySQL 미설치 시 `docker compose up` 권장

---

*Last updated: 2026-04-14 (문서 v2 재구조화 + 4문서 병합 완료, Phase 1 착수 대기)*
