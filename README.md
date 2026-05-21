# HERE:O

<div align="center">

<img src="docs/images/logo.png" alt="HERE:O Logo" width="200"/>

**실시간 실내 재난 감지 및 구조 의사결정 지원 시스템**

</div>

---

## 1. Background

실내 화재 대응 과정에서 인원 분포와 위험 구역 정보의 실시간 확보 난도 문제.
센서 데이터, 화재 이벤트, 관제 화면, 구조 지원 정보의 분산 운영 구조.
현장 판단 지연과 초기 대응 우선순위 혼선 위험.

| 문제 | HERE:O의 해결 방법 |
|------|---------------------|
| 실내 인원/위치 상태 실시간 파악 난도 | WiFi CSI 기반 점유/위치 추정 결과 실시간 수집 및 스트리밍 |
| 화재 이벤트 발생 시 즉시 전파 지연 | Fire Node 이벤트 MQTT 수집 및 Backend 브로드캐스팅 연동 |
| 관제 화면의 통합 가시성 부족 | 건물/층/존 단위 실시간 상태 및 사건 히스토리 UI 제공 |
| 평면도-센서 매핑 작업 부담 | OCR 파이프라인 기반 평면도 처리 및 매핑 보조 자동화 |
| 운영 이슈 추적 기록 분산 | docs 내 handoff/troubleshooting 분리 구조 기반 이력 관리 |

---

## 2. Key Features & System Architecture

### System Architecture

```text
ESP32-S3 Occupancy Nodes + ESP32-C3 Fire Node
                │
                │ UDP / MQTT
                ▼
      Edge Gateway (Raspberry Pi)
                │
                │ MQTT / WebSocket / REST
                ▼
      Spring Boot Backend
      - Device ingest / Incident / FloorPlan / Baseline
      - RabbitMQ / MongoDB / PostgreSQL / S3
                │
      ┌─────────┴─────────┐
      ▼                   ▼
 React Frontend      AI FastAPI + OCR Worker
```

### 주요 기능

| 기능 | 설명 |
|------|------|
| **실시간 점유 추정** | CSI 기반 occupancy/location_zone 추정 및 관제 반영 |
| **화재 이벤트 연동** | Fire sensor 이벤트 수집, 구조 대시보드 경보 전파 |
| **관제 대시보드** | 건물/층/존 상태, 사건 이력, 구조 진행 상태 통합 시각화 |
| **평면도 처리 파이프라인** | S3 업로드, OCR 처리, 존/폴리곤 후처리 및 반영 |
| **운영 안정화 체계** | 캐시/비동기 처리, 브로커 연동, 트러블슈팅 문서 축적 |

### 기술 스택

| 영역 | 기술 |
|------|------|
| **Frontend** | React, TypeScript, Vite, STOMP/SockJS |
| **Backend** | Kotlin, Spring Boot 3.x, JPA, WebSocket, MQTT |
| **AI** | FastAPI, Python, OCR Worker, 모델 후처리 파이프라인 |
| **Embedded** | ESP-IDF, ESP32-S3/C3, Raspberry Pi Gateway |
| **Data/Infra** | PostgreSQL, MongoDB, RabbitMQ, Mosquitto, S3, Nginx, Docker Compose |

### Project Structure

```text
S14P31A206/
├── front/        # 관제 웹
├── backend/      # Spring Boot API + 브로커 연동
├── ai/           # AI 서비스/학습/후처리
├── embedded/     # ESP 노드 + Edge Gateway
├── docs/         # 명세/가이드/handoff/troubleshooting
├── tests/        # 통합/검증 스크립트
└── docker-compose*.yml
```

---

## 3. Setup

### 공통 요구사항

| 항목 | 버전 |
|------|------|
| Docker / Docker Compose | 최신 안정 버전 |
| Java | 21 |
| Node.js | LTS |
| Python | 3.11+ |

### 로컬 인프라 실행

```bash
docker compose -f docker-compose.local.yml up -d
```

---

## 4. Usage

### Backend 실행

```bash
cd backend
./gradlew bootRun
```

### Frontend 실행

```bash
cd front
npm install
npm run dev
```

### AI 환경 동기화

```bash
cd ai
uv sync
```

---

## 5. Documents

- 문서 인덱스: [docs/README.md](docs/README.md)
- API 명세: [docs/api/api-spec.md](docs/api/api-spec.md)
- Device 프로토콜: [docs/protocols/device-device-spec.md](docs/protocols/device-device-spec.md), [docs/protocols/device-server-spec.md](docs/protocols/device-server-spec.md)
- DB 스키마: [docs/data/db-schema.md](docs/data/db-schema.md)
- Handoff: [docs/handoff/](docs/handoff)
- Troubleshooting: [docs/troubleshooting/troubleshooting-based-on-commit-history.md](docs/troubleshooting/troubleshooting-based-on-commit-history.md)

---

## 6. Contributors

| 이름 | 역할 | 담당 |
|------|------|------|
| 윤승혁 | BE / INFRA | Backend API, 브로커/인프라 연동, 운영 배포 체계 |
| 길태환 | FE | 관제 프론트엔드 UI/상태관리/실시간 연동 |
| 박수민 | EMB | Edge Gateway 및 임베디드 수집 경로 |
| 장유진 | EMB / OCR Fusion 일부 | 임베디드 연계 및 OCR Fusion 일부 파이프라인 |
| 이준영 | AI / EMB | AI 서비스 연계 및 임베디드 연동 |
| 이경민 | AI / EMB 초기 테스트 | 초기 모델/파이프라인 검증 및 임베디드 테스트 |

> 작성 기준: `git shortlog -sne --all` 및 실제 커밋 이력 기반 역할 분류.
