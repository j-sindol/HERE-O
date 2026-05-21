<div align="center">

<img src="docs/images/logo.png" alt="HERE:O Logo" width="180"/>

# HERE:O

**실시간 실내 재난 감지 및 구조 의사결정 지원 시스템**

WiFi CSI 기반 비접촉 재실·위치·호흡 감지 + 화재 이벤트 + 도면 OCR을 결합해<br/>
"건물 어디에 사람이 있는가"를 구조 대원에게 실시간으로 전달합니다.

<br/>

![Kotlin](https://img.shields.io/badge/Kotlin-1.9-7F52FF?style=flat-square&logo=kotlin&logoColor=white)
![Spring Boot](https://img.shields.io/badge/Spring_Boot-3.5-6DB33F?style=flat-square&logo=springboot&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![ESP32](https://img.shields.io/badge/ESP32--S3/C3-E7352C?style=flat-square&logo=espressif&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

[문서](docs/README.md) · [아키텍처](#-2-system-architecture) · [시작하기](#-4-getting-started) · [팀](#-7-contributors)

</div>

---

## 📑 Table of Contents

1. [Background](#-1-background)
2. [System Architecture](#-2-system-architecture)
3. [Tech Stack](#-3-tech-stack)
4. [Getting Started](#-4-getting-started)
5. [Project Structure](#-5-project-structure)
6. [Documents](#-6-documents)
7. [Contributors](#-7-contributors)

---

## 🔥 1. Background

실내 화재 대응 과정에서 인원 분포와 위험 구역 정보를 실시간으로 확보하기 어렵습니다. 센서 데이터, 화재 이벤트, 관제 화면, 구조 지원 정보가 분산 운영되어 현장 판단이 지연되고 초기 대응 우선순위에 혼선이 생길 위험이 있습니다.

| 문제 | HERE:O의 해결 방법 |
|------|---------------------|
| 실내 인원/위치 상태 실시간 파악 난도 | WiFi CSI 기반 점유/위치 추정 결과 실시간 수집 및 스트리밍 |
| 화재 이벤트 발생 시 즉시 전파 지연 | Fire Node 이벤트 MQTT 수집 및 Backend 브로드캐스팅 연동 |
| 관제 화면의 통합 가시성 부족 | 건물/층/존 단위 실시간 상태 및 사건 히스토리 UI 제공 |
| 평면도-센서 매핑 작업 부담 | OCR 파이프라인 기반 평면도 처리 및 매핑 보조 자동화 |
| 운영 이슈 추적 기록 분산 | docs 내 handoff/troubleshooting 분리 구조 기반 이력 관리 |

---

## 🏗 2. System Architecture

```text
   ESP32-S3 Occupancy Nodes (CSI tx/rx)        ESP32-C3 Fire Node
                  │                                     │
                  │  UDP                                │  UDP
                  └──────────────┬──────────────────────┘
                                 ▼
                    Edge Gateway (Raspberry Pi)
                                 │  MQTT / WebSocket(WSS)
                                 ▼
        ┌────────────────────────────────────────────────────┐
        │                Spring Boot Backend                  │
        │  Device ingest · Incident · FloorPlan · Baseline    │
        │  PostgreSQL · MongoDB · RabbitMQ · MQTT · S3        │
        └───────────────┬────────────────────┬────────────────┘
                        │ REST / STOMP(WSS)   │ RabbitMQ (Web-STOMP)
                        ▼                     ▼
                 React Frontend        AI (FastAPI + OCR Worker)
               (관제 대시보드)         재실·호흡·위치 추론 / 도면 OCR
```

> 모든 외부 트래픽은 nginx(443)를 경유하며, TLS는 Let's Encrypt로 자동 갱신됩니다. 통신 계약 상세는 [docs/protocols/](docs/protocols)·[docs/api/api-spec.md](docs/api/api-spec.md) 참고.

### 주요 기능

| 기능 | 설명 |
|------|------|
| **실시간 점유 추정** | CSI 기반 occupancy / location_zone 추정 및 관제 반영 |
| **화재 이벤트 연동** | Fire sensor 이벤트 수집, 구조 대시보드 경보 전파 |
| **관제 대시보드** | 건물/층/존 상태, 사건 이력, 구조 진행 상태 통합 시각화 |
| **평면도 처리 파이프라인** | S3 업로드 → OCR 처리 → 존/폴리곤 후처리 및 반영 |
| **운영 안정화 체계** | 캐시/비동기 처리, 브로커 연동, 트러블슈팅 문서 축적 |

---

## 🧰 3. Tech Stack

| 영역 | 기술 |
|------|------|
| **Frontend** | ![React](https://img.shields.io/badge/React-61DAFB?style=flat-square&logo=react&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white) ![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat-square&logo=vite&logoColor=white) ![Tailwind CSS](https://img.shields.io/badge/Tailwind-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white) |
| **Backend** | ![Kotlin](https://img.shields.io/badge/Kotlin-7F52FF?style=flat-square&logo=kotlin&logoColor=white) ![Spring Boot](https://img.shields.io/badge/Spring_Boot-6DB33F?style=flat-square&logo=springboot&logoColor=white) ![Java](https://img.shields.io/badge/Java_21-007396?style=flat-square&logo=openjdk&logoColor=white) |
| **AI** | ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white) |
| **Embedded** | ![Espressif](https://img.shields.io/badge/ESP--IDF-E7352C?style=flat-square&logo=espressif&logoColor=white) ![Raspberry Pi](https://img.shields.io/badge/Raspberry_Pi-A22846?style=flat-square&logo=raspberrypi&logoColor=white) |
| **Data / Infra** | ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white) ![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=flat-square&logo=mongodb&logoColor=white) ![RabbitMQ](https://img.shields.io/badge/RabbitMQ-FF6600?style=flat-square&logo=rabbitmq&logoColor=white) ![Mosquitto](https://img.shields.io/badge/Mosquitto-3C5280?style=flat-square&logo=eclipsemosquitto&logoColor=white) ![Nginx](https://img.shields.io/badge/Nginx-009639?style=flat-square&logo=nginx&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white) |

---

## 🚀 4. Getting Started

### 사전 요구사항

| 항목 | 버전 |
|------|------|
| Docker / Docker Compose | 최신 안정 버전 |
| Java | 21 |
| Node.js | LTS (22 권장) |
| Python | 3.11+ (`uv`) |

### 1) 로컬 인프라 기동

```bash
# 저장소 루트 — Postgres / Mongo / RabbitMQ / Mosquitto
docker compose -f docker-compose.local.yml up -d
```

### 2) 도메인별 실행

```bash
# Backend → http://localhost:8080
cd backend && ./gradlew bootRun --args='--spring.profiles.active=local'

# Frontend → http://localhost:5173
cd front && npm install && npm run dev

# AI → http://localhost:8000
cd ai && uv sync --group dev && uv run uvicorn backend.main:app --reload
```

> 환경 변수와 빌드/배포 전체 절차는 [exec/build-and-deploy.md](exec/build-and-deploy.md) 참고.

---

## 📂 5. Project Structure

```text
S14P31A206/
├── front/        # 관제 웹 (React + Vite)            → front/README.md
├── backend/      # Spring Boot API + 브로커 연동       → backend/README.md
├── ai/           # AI 추론·학습·OCR (FastAPI)         → ai/README.md
├── embedded/     # ESP 노드 + Edge Gateway           → embedded/README.md
├── docs/         # 명세/가이드/handoff/troubleshooting → docs/README.md
├── exec/         # 포팅 매뉴얼 (빌드/배포·외부서비스·DB·시연)
├── convention/   # 팀 공통 컨벤션 (git, jira)
├── nginx/ · mosquitto/ · rabbitmq/   # 인프라 설정
├── tests/        # 통합/검증 스크립트
└── docker-compose*.yml
```

각 도메인 폴더는 전용 `README.md`(현황/사용법)와 `CLAUDE.md`/`AGENTS.md`(작업 규칙)를 가집니다.

---

## 📚 6. Documents

| 문서 | 내용 |
|------|------|
| [docs/README.md](docs/README.md) | 전체 문서 인덱스 |
| [docs/api/api-spec.md](docs/api/api-spec.md) | FE ↔ BE REST / WebSocket(STOMP) API 명세 |
| [docs/protocols/device-server-spec.md](docs/protocols/device-server-spec.md) | RPi·화재노드 ↔ 서버 (MQTT/WSS/RabbitMQ) 명세 |
| [docs/protocols/device-device-spec.md](docs/protocols/device-device-spec.md) | ESP 노드 ↔ RPi (UDP/CSI) 명세 |
| [docs/data/db-schema.md](docs/data/db-schema.md) | DB 스키마 (DBML / SQL 포함) |
| [docs/handoff/](docs/handoff) | 도메인 간 인수인계 문서 |
| [docs/troubleshooting/](docs/troubleshooting) | 운영 트러블슈팅 이력 |
| [exec/](exec) | 포팅 매뉴얼: 빌드/배포 · 외부 서비스 · DB 덤프 · 시연 시나리오 |

---

## 👥 7. Contributors

| 이름 | 역할 | 담당 |
|------|------|------|
| 윤승혁 | BE / INFRA | Backend API, 브로커/인프라 연동, 운영 배포 체계 |
| 길태환 | FE | 관제 프론트엔드 UI/상태관리/실시간 연동 |
| 박수민 | EMB | Edge Gateway 및 임베디드 수집 경로 |
| 장유진 | EMB / OCR Fusion 일부 | 임베디드 연계 및 OCR Fusion 일부 파이프라인 |
| 이준영 | AI / EMB | AI 서비스 연계 및 임베디드 연동 |
| 이경민 | AI / EMB 초기 테스트 | 초기 모델/파이프라인 검증 및 임베디드 테스트 |

> 작성 기준: `git shortlog -sne --all` 및 실제 커밋 이력 기반 역할 분류.

---

<div align="center">

**HERE:O** · SSAFY 14기 자율 프로젝트 (S14P31A206)

</div>
