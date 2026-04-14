# Plan — see-through 개발 작업 기획서

> **문서 역할**: Claude 개발 세션 + SSAFY 팀 제품 개발 전체 Phase 로드맵.
> 기존 하네스 4문서(Claude 세션 추적)와 SSAFY 00-프로젝트-관리/ 4문서(task_1~6)를 **병합**하여 단일 4문서 체제로 운영한다.
> v2 공식 기준(`주거용 재난 대응 플랫폼`, D10~D20)에 정렬됨.

---

## 1. 프로젝트 개요

| 항목 | 내용 |
|---|---|
| 프로젝트명 | see-through (SSAFY 코드 `S14P31A206`) |
| 참조 오픈소스 | RuView (필요 시 별도 디렉토리로 가져옴) |
| 핵심 목표 | 카메라 없이 공간의 전파 지문을 읽는 **주거용 재난 대응 플랫폼** |
| MVP 시나리오 | 화재 단일 이벤트 |
| 1차 사용자 | 소방관 |
| 메인 출력 | 방별 `clear / not_clear / unknown` + Layer A/B/E 설명 |
| 팀 구성 | 6명 (임베디드 2 / Java 2 / Python·AI 2) |
| 기술 스택 | Spring Boot + Python(FastAPI) + ESP-IDF(C) + React+Vite+PWA+Three.js |

---

## 2. 4문서 체제 (병합판)

| 문서 | 역할 |
|---|---|
| [plan.md](plan.md) | 전체 로드맵 · Phase 0~8 · 게이트 규칙 |
| [task.md](task.md) | 현재 활성 Phase 상세 실행 계획 |
| [history.md](history.md) | 영구 작업 이력 · 세션 재시작 시 맥락 복원 |
| [checklist.md](checklist.md) | 현재 Phase DoD (완료 기준) |

**병합 원칙**:
- 원본 SSAFY 00-프로젝트-관리/의 task_1~6, checklist_1~6, plan.md, history.md는 `docs/archive/projects-see-through-v1/planning/00-프로젝트-관리/`에 보존 (검증용 참조)
- 이 plan.md가 단일 진실 원천(single source of truth)

---

## 3. 운영 원칙

- **순차 진행**: Phase 0 → 1 → 2 → ... → 8 순서.
- **Phase 게이트**: 각 Phase 종료 시 `checklist.md` 모든 필수 항목을 통과해야 다음 Phase로.
- **재오픈**: 회귀 발생 시 `history.md`에 `reopened` 기록, 해당 Phase로 복귀.
- **상태값**: `todo` / `in_progress` / `blocked` / `done` / `reopened`.

---

## 4. Phase 로드맵 (전체)

| Phase | 제목 | 출처 | 상태 |
|---|---|---|---|
| 0 | Advanced Harness v1.7.0 적용 | 하네스 | ✅ done (2026-04-13) |
| 1 | 스캐폴딩 검증 (api/csi/esp-node 빌드·기동) | 하네스 | ⏳ in_progress (대기) |
| 2 | Dashboard 스캐폴딩 + 스킬 보강 | 하네스 | todo |
| 3 | 제품 KPI·실험 계약 고정 | ← SSAFY Task 1 (v2 정렬) | todo |
| 4 | 계측 환경·CSI 수집 파이프라인 | ← SSAFY Task 2 (v2 정렬) | todo |
| 5 | 핵심 탐지 엔진 (baseline·residual·verdict) | ← SSAFY Task 3 (v2 정렬) | todo |
| 6 | 설명 가능성·센서 융합 (Layer A/B/E) | ← SSAFY Task 4 (v2 정렬) | todo |
| 7 | 시연·운영 안정화 (화재 시나리오 E2E) | ← SSAFY Task 5 (v2 정렬) | todo |
| 8 | RF Structural Prior 연구축 검증 | ← SSAFY Task 6 (v2 정렬) | todo |

---

## 5. Phase 상세

### Phase 0 — Advanced Harness v1.7.0 적용 ✅

완료일: 2026-04-13. 산출: `.claude/` 26 skills + 29 agents + 11 commands + 7 hooks, `api/` `csi/` `esp-node/` 베이스, `CLAUDE.md`, 4문서 초기화, 신규 스킬 2개 하네스 역전파.

### Phase 1 — 스캐폴딩 검증 ⏳

**목적**: 복사된 베이스 코드 3종의 실빌드·기동 및 통신 가능성 확인.

| 단계 | 작업 | 검증 |
|---|---|---|
| 1-A | `api/` Gradle 빌드 + bootRun | `http://localhost:8080/health` 200 |
| 1-B | `csi/` uvicorn 실행 + Swagger | `http://localhost:8000/docs` 로드 |
| 1-C | api ↔ csi REST 호출 PoC | api에서 csi `/health` 호출 성공 |
| 1-D | `esp-node/` cmake 빌드 | 컴파일 오류 없음 |
| 1-E | docker compose 통합 (선택) | api + csi + MySQL 동시 기동 |

### Phase 2 — Dashboard 스캐폴딩 + 스킬 보강

- `dashboard/` Vite + React 19 + PWA 스캐폴딩
- Three.js + R3F 최소 Scene 구현
- WebSocket 연결 PoC (api → dashboard)
- `react-vite-pwa-guidelines` / `threejs-realtime-guidelines` 실사용 패턴 보강 후 역전파

### Phase 3 — 제품 KPI·실험 계약 고정 (← Task 1, v2 정렬)

**목적**: `우리가 무엇을 만들고 무엇을 만들지 않는지`를 v2 기준으로 확정.

| 항목 | v1 (폐기) | v2 (확정) |
|---|---|---|
| 주력 서비스 | Restricted Room Integrity Monitoring | **주거용 재난 대응 플랫폼** — 화재 시점 방별 재실자 단서 제공 |
| 1차 사용자 | 설비/보안 운영 | **소방관** |
| MVP 이벤트 | 일반 점유·구조 변화 | **화재 단일 시나리오** |
| 메인 출력 | zone 점유 + STILL/ACTIVE | **room `clear / not_clear / unknown`** + Layer A/B/E 설명 |
| 보조 시연 | 저시야 구조 지원 | demo stretch (F5 heatmap, RF Structural Prior 힌트) |

**비목표** (v2 유지): through-wall camera / person identification / 정밀 3D 복원 / zero-shot 구조 복원 / 전술 진입 지시.

**KPI 체계 (v2)**:

- 방별 clear/not-clear 정확도 (시연 반복 검증)
- 화재 트리거 → 대시보드 wake latency (목표: ≤ 500ms)
- Layer A/B/E explanation 납득도 (정성 평가)
- 모듈 생존률 70% 이상에서 room verdict 유지율
- P1~P7 운영 원칙 준수 (프라이버시, 감사 로그)

**산출물**: 단일 주력 서비스 정의 + 비목표 목록 + KPI 표 + 실험 환경 매트릭스 + 데이터 라벨링 정책.

**입력 문서**: [01-기획/BOUNDARY.md](01-기획/BOUNDARY.md) · [01-기획/STRATEGY_RESET.md](01-기획/STRATEGY_RESET.md) · [01-기획/SERVICE_VALUE_REVIEW.md](01-기획/SERVICE_VALUE_REVIEW.md) · [01-기획/PRD.md](01-기획/PRD.md) · [01-기획/RF_STRUCTURAL_PRIOR.md](01-기획/RF_STRUCTURAL_PRIOR.md) · [decisions.md](decisions.md) (D10~D20).

### Phase 4 — 계측 환경·CSI 수집 파이프라인 (← Task 2)

**목적**: ESP32 CSI 수집, 시간 정렬, 메타데이터 파이프라인이 반복 가능한 수준으로 안정화.

주요 작업:
- 노드 배치 규격 확정 (송수신 수, 설치 높이, 구역 분할, 링크 수)
- CSI raw dump + timestamp + channel + antenna + subcarrier + packet health 저장
- 메타데이터 결합 (room id / node placement / channel / calibration / 온습도 / door event / optional mmWave)
- 노드 간 시간 정렬과 무결성 검증 (누락 프레임·이상 burst 감지)
- baseline 캡처 프로토콜 (공실 상태 반복 측정, 72시간 초기 학습)
- 수집 재현성 테스트

**v2 정렬 포인트**: baseline은 `10초 quick calibration`이 아니라 `72시간 집중 학습 + 5분마다 30초 샘플링` 구조 (PRD_v2).

### Phase 5 — 핵심 탐지 엔진 (← Task 3)

**목적**: `baseline → residual → room verdict / Layer A/B/E` 흐름 구현.

주요 작업:
- CSI 전처리 (amplitude/phase, noise 제거, outlier, phase sanitization)
- baseline 생성 (공실 상태 안정 구간 → 벡터 또는 분포 모델)
- residual 생성 (현재 CSI vs baseline 정량화)
- zone mapping (링크 패턴 → 구역별 점수)
- **verdict 생성**: `clear / not_clear / unknown` 3상태 (v2 기준)
- Layer A (baseline snapshot) / Layer B (current) / Layer E (movement log) 표현
- offline evaluation (F1, zone hit, latency, false positive/day)

**v2 정렬 포인트**: `BPM` / `breathing` / `person_id` / `triage` 필드 전면 제거. 평시·재난 두 채널 구조.

### Phase 6 — 설명 가능성·센서 융합 (← Task 4)

**목적**: CSI 단독 한계 보완 + 운영자 설명력 강화.

주요 작업:
- alert taxonomy 확정 (v2: clear / not_clear / unknown 3상태 + explanation panel에서 Layer A/B/E 근거)
- evidence model (각 verdict가 어떤 feature / 어떤 time window에서 나왔는지)
- fusion 로직 (도어 이벤트 / 온습도 / optional mmWave → drift vs anomaly 재판정)
- 설명 포맷 (cause tag, zone, confidence, supporting evidence, 소방관 30초 내 이해)
- 비교 평가 (`CSI only` vs `fusion`)

**v2 정렬 포인트**: 화재 연기·어둠·가림 상황에서 작동. auxiliary sensor 없어도 `room verdict`는 유지되어야 함.

### Phase 7 — 시연·운영 안정화 (← Task 5)

**목적**: 반복 가능한 end-to-end 화재 시연 완성.

주요 작업:
- 설치·캘리브레이션 runbook
- **화재 메인 시나리오**: 평시 sleeping → 화재경보기 트리거 → ≤500ms wake → room 색상 변경 → 방 클릭 drill-down → QR 스캔 · 토큰 획득 → 소방관 진입 판단
- 운영자용 timeline / verdict view
- failure recovery (센서 누락 / baseline 훼손 / 캘리브레이션 실패 fallback)
- 반복 시연 검증 (성공률, setup time, 복구 시간)

**v2 정렬 포인트**: 시연 톤은 `전술 침투`보다 `재난 대응 보조`. heatmap(F5)은 stretch.

### Phase 8 — RF Structural Prior 연구축 (← Task 6)

**목적**: 구조 prior가 메인 엔진의 설명력·시연 범위를 실제로 확장하는지 검증.

주요 작업:
- 연구 데이터셋 (공실 반복 측정 / 구조가 다른 방 / 문 열림·닫힘 / 큰 장애물 추가·제거)
- 중간 표현 생성 (attenuation-like image / link anomaly map / temporal stability / delay-like proxy 중 최소 2개)
- coarse prior 모델 (opening candidate / obstruction / layout class / wall likelihood)
- `prior only` · `residual only` · `prior + residual` 비교
- **통합 여부 결정**: `core MVP 포함` 또는 `연구 브랜치 유지`

**v2 정렬 포인트**: 메인 제품 방향을 뒤집기 위한 것이 아님. 구조 prior 실패해도 Phase 3~7 성과는 유효.

---

## 6. 프로젝트 완료 기준

**1차 완료** (Phase 3~7):
- Phase 3~7 체크리스트 모두 통과
- 화재 시나리오에서 방별 `clear/not-clear` 반복 가능
- 소방관이 Layer A/B/E 설명을 납득
- 시연이 반복 재현성과 안정성 확보

**2차 완료** (Phase 8):
- RF Structural Prior가 메인 엔진 대비 명확한 보조 가치 증명
- 또는 `연구 브랜치 유지` 결정 명시

---

## 7. Known Issues / 남은 결정 사항

| 항목 | 상태 | 관련 문서 |
|---|---|---|
| F5 heatmap MVP 범위 | Open | [01-기획/ISSUE.md](01-기획/ISSUE.md) ISS-V2-002 |
| baseline 재학습 정책 | Open | ISS-V2-001 |
| alert taxonomy 문구 확정 | Open | ISS-V2-003 |
| API 오케스트레이션 책임 분리 (`api` vs `csi`) | Open | ISS-V2-004 |
| 실험 프로토콜·KPI 샘플 수 | Open | ISS-V2-005 |
| 주민 동의·감사 운영 플로우 | Open | ISS-V2-006 |
| Java ↔ Python 통신 방식 (REST vs RabbitMQ) | REST 우선 | [03-개발/](03-개발/) |
| `dashboard/` 베이스 코드 | 미존재 (Phase 2에서 스캐폴딩) | — |

---

## 8. v2 정렬 변경 요약 (2026-04-14)

- 문서 구조: `docs/projects/see-through/` → `docs/{01~05, archive/}` 승격
- v2 suffix 제거: `PRD_v2.md` → `PRD.md` / `STRATEGY_RESET_v2.md` → `STRATEGY_RESET.md` / `phase3-4~6-v2.md` → `02-설계/*.md`
- SSAFY 00-프로젝트-관리/ 4문서 → 이 plan.md에 병합 (원본은 archive 보존)
- task_1~6 용어를 v2 기준으로 재정렬 (주력 서비스명, 비목표, KPI, 시나리오)

---

*Last updated: 2026-04-14 (Phase 0 완료, Phase 1 착수 대기, 문서 v2 재구조화 완료)*
