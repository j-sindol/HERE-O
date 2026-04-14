# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## 프로젝트 정체

- **프로젝트명:** see-through (SSAFY 14기 자율 프로젝트, 코드 `S14P31A206`)
- **참조 오픈소스:** RuView — 필요 시 별도 디렉토리로 clone하여 참조
- **목적:** ESP32 기반 WiFi CSI 신호로 무카메라 실내 공간 상태 해석 (변화 탐지 → 호흡·인원·자세 확장)
- **현재 단계:** 기획 마무리 + 구현 착수 직전 (Phase 0 하네스 완료, Phase 1 스캐폴딩 검증 대기)

기획 문서는 2026-04-14 기준 `docs/{01-기획, 02-설계, 03-개발, 04-테스트, 05-배포-운영}/`로 평탄화되었다 (이전 `docs/projects/see-through/`는 `docs/archive/projects-see-through-v1/`에 보존). 본 CLAUDE.md는 코드/하네스 관점의 작업 가이드를 다룬다.

---

## Monorepo Structure

본 레포는 **복합 스택 모노레포**다. 4개 컴포넌트가 독립적으로 동작하며 WebSocket/REST/RabbitMQ로 통신한다.

```
S14P31A206/
├── api/                  # Spring Boot 3 + Java 21 (REST + WebSocket)
├── csi/                  # FastAPI (Python) — CSI 신호처리·FFT·영역 감지
├── esp-node/             # ESP-IDF (C) — ESP32 펌웨어 (CSI 수집·FTM·TDMA)
├── dashboard/            # React 19 + Vite + PWA + Three.js (3D 히트맵) [예정]
├── docs/                 # 단일 4문서 체제 + 01~05 기획 구조 (2026-04-14 병합)
│   ├── plan.md           # 하네스 Phase 0~8 통합 로드맵 (SSAFY task_1~6 흡수)
│   ├── task.md
│   ├── history.md
│   ├── checklist.md
│   ├── decisions.md      # 의사결정 로그 (D10~D20)
│   ├── hardware-purchase-list.md
│   ├── 01-기획/          # PRD, 전략, 사용자 스토리, 경쟁 분석, ISSUE 등
│   ├── 02-설계/          # 기능 명세, 아키텍처, 화면/API/데이터
│   ├── 03-개발/          # 환경 설정, 개발 컨벤션, ESP32 PoC
│   ├── 04-테스트/        # 테스트 계획서·케이스
│   ├── 05-배포-운영/     # 배포 가이드, 운영 매뉴얼
│   └── archive/          # v1 및 v2 drafts 스냅샷 보존
├── convention/           # Git/Jira 컨벤션
├── .gitlab/              # GitLab 이슈/MR 템플릿
├── .claude/              # Advanced Harness 자산 (skills/agents/hooks/commands)
└── CLAUDE.md             # 이 파일
```

### 통신 흐름 (확정)

```
ESP32 노드 (C, esp-node/)
  │ TCP/UDP — CSI 프레임 (470B × 20Hz)
  ↓
Spring Boot (api/)
  ├── WebSocket → React + Three.js (dashboard/)
  ├── REST 또는 RabbitMQ → Python (csi/)
  └── MySQL → 세션·노드·이벤트 저장
```

### 디렉토리 명명 원칙

각 디렉토리명은 기획 문서 용어와 일치한다 — `csi`(CSI 신호처리), `esp-node`(ESP32 노드), `dashboard`(3D 영역 히트맵 대시보드), `api`(중심 API 서버).

---

## Backend: api/ (Spring Boot)

### Prerequisites

- Java 21
- Gradle (Wrapper 포함)
- Docker (선택 — docker-compose.yaml 제공)

### Setup & Run

```bash
cd api
./gradlew bootRun           # 개발 서버 (기본 포트 8080)
./gradlew build             # JAR 빌드
./gradlew test              # 단위 테스트
docker compose up           # Docker 환경
```

### Architecture

- Controller → Service → Repository (3계층)
- JPA Entity (Lombok + @PrePersist 패턴)
- Spring Security JWT Filter (jjwt 0.12.x, Refresh Token Rotation)
- ErrorCode + BusinessException + GlobalExceptionHandler
- ApiResponse<T> 표준 응답 래퍼
- WebSocket: STOMP 기반 (대시보드 실시간 데이터 푸시)

스킬: `spring-boot-guidelines` 자동 활성화 (api/src/main/**/*.java)

---

## Signal Processing: csi/ (FastAPI)

### Prerequisites

- Python 3.12
- uv (권장) 또는 pip
- numpy, scipy (CSI 신호처리)

### Setup & Run

```bash
cd csi
uv venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
uv pip install -e .[dev]
uvicorn backend.main:app --reload --port 8000
pytest tests/                # 테스트
docker compose up            # Docker 환경
```

### Architecture

- FastAPI + SQLModel + async
- Domain-Driven Design (`backend/domain/{entity}/`)
- Repository 패턴 + DTO 검증 (Pydantic)
- 기능: CSI 전처리, FFT, baseline/residual, 영역 감지

스킬: `fastapi-backend-guidelines` 자동 활성화 (csi/**/*.py)
테스트 스킬: `pytest-backend-testing` (csi/tests/**/*.py)

### Java ↔ Python 통신

기획 문서(progress/phase3-1)에 따르면 **REST API로 시작 → 성능 병목 시 RabbitMQ 전환**. 현재는 REST로 시작.

---

## Firmware: esp-node/ (ESP-IDF C)

### Prerequisites

- ESP-IDF v5.x
- PlatformIO (선택 — VS Code 통합 시 권장)
- ESP32 보드 (CSI/FTM 지원)

### Setup & Run

```bash
cd esp-node
. $IDF_PATH/export.sh        # ESP-IDF 환경 활성화 (Linux/Mac)
%IDF_PATH%\export.bat        # Windows
idf.py build
idf.py -p COMx flash monitor # 보드 연결 후 플래시 + 시리얼 모니터

# 또는 PlatformIO
pio run -t upload
pio device monitor

# 단위 테스트 (Unity)
mkdir build && cd build && cmake .. && make
make test
```

### Architecture

- HAL Ops Table 패턴 (function pointer table)
- FreeRTOS static task/queue/semaphore (no malloc)
- ISR-safe ring buffer
- CSI API: `esp_wifi_set_csi_config`, `esp_wifi_set_csi_rx_cb`
- FTM API: `esp_wifi_ftm_initiate_session`
- Unity 테스트 프레임워크

스킬: `embedded-c-guidelines` 자동 활성화 (esp-node/**/*.c, *.h)

### 미확정 사항

- 아두이노 IDE 사용 안 함 (ESP-IDF 또는 PlatformIO + ESP-IDF 프레임워크)
- TDMA 메시 통신 프로토콜 — Phase 3-2에 정의됨

---

## Frontend: dashboard/ (React + Vite + PWA + Three.js) — 예정

### Setup (스캐폴딩 시점에 실행)

```bash
pnpm create vite@latest dashboard --template react-ts
cd dashboard
pnpm add -D vite-plugin-pwa workbox-window
pnpm add react-router-dom three @react-three/fiber @react-three/drei
pnpm add -D @types/three
pnpm dev          # 개발 서버 (기본 3000)
pnpm build        # 프로덕션 빌드
```

### Architecture (계획)

- React 19 + TypeScript
- Vite 빌드 + vite-plugin-pwa (PWA manifest + service worker)
- React Router v6 (Next.js App Router 미사용)
- Three.js + R3F (3D 영역 히트맵 + 인원 마커 + 실시간 업데이트)
- WebSocket 클라이언트 (Spring STOMP 연동)
- Capacitor 변환 (태블릿 PWA → 네이티브 옵션)
- UI 라이브러리 미확정 (TailwindCSS / MUI / Ant Design 중 선택)

스킬:
- `react-vite-pwa-guidelines` (Vite + PWA + Router)
- `threejs-realtime-guidelines` (Three.js + R3F + 실시간 데이터)
- `vercel-react-best-practices` (성능 최적화 보조)

### 주의

`nextjs-frontend-guidelines` 스킬은 **이 프로젝트에서 비활성화**됨 (App Router 미사용). pathPattern을 `_disabled_`로 지정.

---

## RuView 참조 코드 사용 규칙

RuView는 **참조 오픈소스**다 (기존 `docs/projects/see-through/README.md` 명시 사항, 이제 `docs/archive/projects-see-through-v1/README.md`에 보존). 필요 시점에 다음 방식으로 가져온다:

```bash
# 옵션 1: 별도 디렉토리에 clone (gitignore 권장)
git clone <ruview-repo-url> ruview-reference

# 옵션 2: 특정 파일만 wget으로 가져오기
```

**원칙:**
- RuView 코드를 직접 import하지 않고 참조하여 자체 구현
- RuView의 신호처리 로직은 `csi/`에 자체 구현으로 재작성
- 라이선스 확인 후 사용

---

## Agent 작업 문서 체계 (단일 병합 4문서)

2026-04-14부터 **SSAFY 팀 4문서 + 하네스 4문서는 단일 세트로 병합**되었다. 구 `planning/00-프로젝트-관리/` (task_1~6, checklist_1~6 등)는 `docs/archive/projects-see-through-v1/planning/00-프로젝트-관리/`에 보존되며, 모든 진행 관리는 `docs/` 루트의 4문서로 일원화된다.

### 병합 4문서 (`docs/` 루트)

```
docs/
├── plan.md       # 전체 Phase 0~8 로드맵 (SSAFY task_1~6 흡수 + v2 정렬)
├── task.md       # 현재 활성 Phase 상세 실행 계획
├── history.md    # 영구 작업 이력 (세션 재시작 시 맥락 복원)
└── checklist.md  # 현재 Phase DoD
```

- 단일 진실 원천(single source of truth)
- `session-start-docs-loader` 훅이 세션 시작 시 자동 로드
- `dev-qa-loop`, `quality-gate`, `harness-plan-sync` 등 커맨드가 이 문서에 의존

### 기획·설계 문서 (`docs/01-기획 ~ 05-배포-운영/`)

제품 기획·설계·개발·테스트·운영 문서는 `docs/01-기획/`, `02-설계/`, `03-개발/`, `04-테스트/`, `05-배포-운영/`에 위치한다. 팀 공유 문서이며, 수정 필요 시 팀 합의를 전제로 한다.

### 작업 시작 시 (필수)

```
1. docs/history.md 읽기      (이전 작업 맥락)
2. docs/task.md 읽기         (현재 작업 범위)
3. docs/checklist.md 읽기    (완료 기준)
4. (필요 시) docs/01-기획/PRD.md 참조 (제품 기획 맥락)
```

### 작업 완료 시 (필수)

```
1. docs/checklist.md 최종 검증 항목 체크
2. docs/history.md 업데이트
3. docs/task.md 완료 항목 표시
4. docs/plan.md 해당 Phase 항목 체크
```

---

## 병렬 세션 작업 규칙

이 프로젝트는 4개 스택 + 6명 팀이라 **병렬 세션 충돌 가능성**이 높다.

### 격리 원칙

| 담당 영역 | 수정 가능 디렉토리 | 수정 금지 |
|---|---|---|
| Java/Spring | `api/**` | `csi/`, `esp-node/`, `dashboard/`, 루트 `docs/` |
| Python/CSI | `csi/**` | `api/`, `esp-node/`, `dashboard/`, 루트 `docs/` |
| ESP32 | `esp-node/**` | `api/`, `csi/`, `dashboard/`, 루트 `docs/` |
| React/3D | `dashboard/**` | `api/`, `csi/`, `esp-node/`, 루트 `docs/` |

### 공통 규칙

- 루트 `docs/` 4문서는 **단일 세션만 수정** (병합 충돌 방지)
- `.claude/skills/skill-rules.json`은 일괄 세션에서만 수정
- `CLAUDE.md`는 일괄 세션 전용

---

## Hooks 동작

복사된 `.claude/hooks/`는 다음 자동화를 제공한다:

| 훅 | 시점 | 역할 |
|---|---|---|
| `session-start-docs-loader` | UserPromptSubmit | 세션 시작 시 4문서 읽기 지시 출력 |
| `skill-activation-prompt` | UserPromptSubmit | 키워드/파일 매칭 기반 스킬 활성화 |
| `docs-update-reminder` | Stop | 세션 종료 시 history.md 업데이트 리마인더 |
| `post-tool-use-tracker` | PostToolUse | 변경 파일·도구 사용 추적 (DoD 증거) |
| `tsc-check` | PostToolUse | TypeScript 타입 검사 (dashboard 작업 시) |
| `pr-review-trigger` | PostToolUse | PR 리뷰 자동 트리거 |

---

## 사용 가능한 커맨드

```
/harness-plan-sync       — 다음 미완료 Phase의 task.md 자동 생성
/harness-docs-update     — 4문서 일괄 업데이트
/quality-gate            — checklist.md DoD 증거 기반 PASS/NEEDS WORK 판정
/dev-qa-loop             — 구현 → 판정 → 수정 사이클 최대 3회
/harness-changelog       — CHANGELOG 자동 생성
/harness-backport        — 발견한 패턴을 Claude-Harness 레포로 역전파
```

---

## 환경 변수

각 스택의 `.env.example`을 복사해 `.env` 작성:

- `api/.env` — DB 접속 정보, JWT 시크릿
- `csi/.env` — DB 접속 정보, ML 모델 경로
- `esp-node/sdkconfig` — ESP-IDF 보드별 설정
- `dashboard/.env` — `VITE_API_BASE_URL`, `VITE_WS_URL`

---

## Git 워크플로우

- 메인 브랜치: `master` (또는 `main` — `.gitlab/` 컨벤션 확인)
- GitLab 기반 (SSAFY) — `.gitlab/issue_templates/`, `.gitlab/merge_request_templates/` 활용
- 커밋 메시지 규칙: `convention/git_convention.md` 참조
- Jira 연동: `convention/jira_convention.md` 참조

---

*하네스 v1.7.0 (skill-rules.json v1.4) 적용일: 2026-04-13*
*적용 자산: 26개 스킬 + 29개 에이전트 + 11개 커맨드 + 7개 훅 + 3개 베이스 스택*
