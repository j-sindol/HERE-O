<div align="center">

# ⚙️ HERE:O — Backend

**디바이스 데이터 수집 · 인시던트 관리 · 실시간 브로드캐스트 API**

RPi·화재노드 데이터 수집, 건물/세대/디바이스/인시던트 관리, 실시간(STOMP) 전파, AI 도면 OCR 연동을 담당하는 Spring Boot 서버.

<br/>

![Kotlin](https://img.shields.io/badge/Kotlin-1.9.25-7F52FF?style=flat-square&logo=kotlin&logoColor=white)
![Spring Boot](https://img.shields.io/badge/Spring_Boot-3.5.0-6DB33F?style=flat-square&logo=springboot&logoColor=white)
![Java](https://img.shields.io/badge/Java-21-007396?style=flat-square&logo=openjdk&logoColor=white)
![Gradle](https://img.shields.io/badge/Gradle-8.14-02303A?style=flat-square&logo=gradle&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-FF6600?style=flat-square&logo=rabbitmq&logoColor=white)

</div>

> 상위 작업 규칙은 루트 [../CLAUDE.md](../CLAUDE.md)를 따릅니다.

---

## 🧰 Tech Stack

| 구분 | 내용 |
|------|------|
| 언어 | Kotlin 1.9.25 / Java (toolchain) 21 |
| 프레임워크 | Spring Boot 3.5.0 (servlet, 내장 Tomcat) |
| 빌드 | Gradle 8.14 (Kotlin DSL) |
| RDB | PostgreSQL 16 + Spring Data JPA / Hibernate, Flyway 마이그레이션 |
| Document DB | MongoDB 7 (도면 폴리곤 — 현재 RMQ 메시지로 이전, 하위호환 유지) |
| 메시징 | RabbitMQ (AMQP), MQTT (Eclipse Paho) |
| 실시간 | WebSocket + STOMP |
| 캐시 | Caffeine |
| 스토리지 | AWS S3 (도면 이미지) |

---

## 📂 Package Structure

```text
backend/src/main/kotlin/com/hereo/backend/
├── baseline/      # 평시 CSI 베이스라인 관리
├── building/      # 건물 / 세대(home) 등록·조회
├── device/        # RPi · ESP · 화재경보기 디바이스 관리
├── floorplan/     # 도면 업로드 · OCR 디스패치 · 폴리곤
├── incident/      # 화재/구조 인시던트, 재실 스냅샷
├── demo/          # 시연용 시나리오
├── stomp/         # WebSocket(STOMP) 실시간 브로드캐스트
├── config/        # 설정 (RabbitMQ, MQTT, S3, WebSocket 등)
├── entity/        # JPA 엔티티
├── repository/    # 데이터 접근 계층
└── common/        # 공통 (예외, 응답 포맷 등)

backend/src/main/resources/
├── application.yml          # 공통 설정 (서버 포트 8080 등)
├── application-local.yml    # 로컬 (postgres/mongo/rabbitmq hereo/hereo)
├── application-prod.yml     # 운영 (전부 환경 변수 주입)
└── db/migration/            # Flyway V1~V5
```

---

## 🚀 Getting Started

```bash
# 로컬 인프라 먼저 기동 (저장소 루트에서)
docker compose -f docker-compose.local.yml up -d

cd backend
./gradlew build -x test                                   # 빌드 (테스트 제외)
./gradlew bootRun --args='--spring.profiles.active=local' # 로컬 실행 → :8080
./gradlew test                                            # 테스트
./gradlew bootJar -x test --no-daemon                     # 운영용 jar (build/libs/*.jar)
```

| 항목 | 값 |
|------|----|
| 서버 포트 | **8080** |
| 프로필 | `SPRING_PROFILES_ACTIVE` (`local` / `prod`) |
| 헬스체크 | `GET /actuator/health` |

---

## ⚙️ Environment Variables (prod)

운영 프로필은 모든 비밀값을 환경 변수로 주입받습니다. 전체 목록·로컬 기본값은 [../exec/build-and-deploy.md](../exec/build-and-deploy.md) §2.1 참고.

| 그룹 | 변수 |
|------|------|
| PostgreSQL | `POSTGRES_HOST/PORT/DB/USER/PASSWORD` |
| MongoDB | `MONGO_HOST/PORT/DB/USER/PASSWORD` |
| RabbitMQ | `RABBITMQ_HOST/PORT/VHOST/USER/PASSWORD` |
| MQTT | `MQTT_HOST/PORT/CLIENT_ID/USER/PASSWORD` |
| AWS S3 | `AWS_REGION/AWS_S3_BUCKET/AWS_ACCESS_KEY/AWS_SECRET_KEY` |
| OCR | `OCR_DISPATCH_MODE`, `OCR_FASTAPI_BASE_URL`, `OCR_FASTAPI_TIMEOUT_MILLIS`, `OCR_FASTAPI_FALLBACK_TO_MQ` |

---

## 🗄 Database

- **PostgreSQL** — 핵심 엔티티(건물/세대/디바이스/인시던트/스냅샷). 스키마는 **Flyway**가 관리하며(`db/migration/V1~V5`, `ddl-auto: none`), 백엔드 기동 시 자동 적용됩니다.
- **MongoDB** — 도면 폴리곤/레이아웃용. 현재는 AI(GPU)가 polygon JSON을 RabbitMQ 메시지로 직접 전달하는 방식으로 이전되어 미사용이나, 하위호환을 위해 유지합니다.

> 스키마 상세: [../docs/data/db-schema.md](../docs/data/db-schema.md)

---

## 🔗 Integration Contracts

| 경계 | 계약 |
|------|------|
| **FE ↔ BE** | REST `/api/v1/**` + WebSocket(STOMP) `/ws`, JSON **camelCase** → [../docs/api/api-spec.md](../docs/api/api-spec.md) |
| **Device ↔ BE** | RPi·화재노드는 nginx 443 경유 MQTT(WSS)/RabbitMQ(Web-STOMP) → [../docs/protocols/device-server-spec.md](../docs/protocols/device-server-spec.md) |
| **BE ↔ AI** | 도면 OCR은 RabbitMQ Web-STOMP(WSS) 워커, AI HTTP 추론 호출 JSON은 **snake_case** (Jackson SNAKE_CASE) |

---

## ⚠️ Notes

- 버그 수정 태스크에 범위 밖 리팩토링을 섞지 않습니다.
- 스키마 변경은 반드시 새 Flyway 마이그레이션(`V{n}__설명.sql`)으로 추가합니다 — 기존 마이그레이션을 수정하지 않습니다.
- 민감 값(`.env`, 키)은 커밋하지 않으며, 운영 비밀값은 GitLab CI/CD Variables로 관리합니다.
