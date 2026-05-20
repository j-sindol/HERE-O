# 빌드 및 배포 가이드 (포팅 매뉴얼)

> S14P31A206 — HERE:O 화재·구조 모니터링 시스템
> GitLab 소스 클론 이후 빌드·배포에 필요한 모든 정보를 정리한 문서입니다.

---

## 1. 기술 스택 및 버전

### 1.1 Backend

| 구분 | 종류 | 버전 | 비고 |
|---|---|---|---|
| 언어 | Kotlin | 1.9.25 | `backend/build.gradle.kts` |
| JVM | Java (eclipse-temurin) | 21 | 빌드: `21-jdk-alpine`, 런타임: `21-jre-alpine` |
| 프레임워크 | Spring Boot | 3.5.0 | spring-dependency-management 1.1.7 |
| WAS | 내장 Tomcat (servlet) | Spring Boot 내장 | `spring-boot-starter-web` (reactive 아님) |
| 빌드 도구 | Gradle | 8.14.4 | `backend/gradle/wrapper/gradle-wrapper.properties` |
| 마이그레이션 | Flyway | Spring Boot 관리 | `backend/src/main/resources/db/migration/` (V1~V5) |

- 서버 포트: **8080**
- 빌드 산출물: `backend/build/libs/*.jar` → 컨테이너 내 `app.jar`

### 1.2 Frontend

| 구분 | 종류 | 버전 |
|---|---|---|
| 런타임 | Node.js | 22 (`node:22-alpine`) |
| 프레임워크 | React | 19.2.4 |
| 빌드 | Vite | 8.0.4 |
| 언어 | TypeScript | 6.0.2 |
| 스타일 | Tailwind CSS | 4.2.2 (`@tailwindcss/vite`) |
| 라우터 | react-router-dom | 7.14.1 |
| 상태관리 | zustand | 5.0.12 |
| HTTP | axios | 1.15.2 |
| 실시간 | @stomp/stompjs 7.3.0 + sockjs-client 1.6.1 | |
| Lint/Format | ESLint 9.39.4 / Prettier 3.8.3 | |

- 빌드 명령: `npm run build` (`tsc -b && vite build`)
- 빌드 산출물: `front/dist/` → nginx `/usr/share/nginx/html`

### 1.3 AI

| 구분 | 종류 | 버전 |
|---|---|---|
| 런타임 | Python | 3.11+ |
| 패키지 관리 | uv | `ai/uv.lock` |
| 서빙 | FastAPI 0.115+ / uvicorn 0.32+ | |
| ML | numpy 1.26+, scipy 1.11+, scikit-learn 1.4+, lightgbm 4.3+, torch 2.5~2.8 | |
| OCR (옵션) | paddleocr 2.7~3.0, paddlepaddle 2.6~3.0 | |
| 연동 | stomp.py 8.1+ (RabbitMQ Web-STOMP/WSS), boto3 1.34+ (S3) | |
| 컨테이너 | `ai/Dockerfile.gpu` (GPU 워커) | |

### 1.4 Embedded

| 디바이스 | 플랫폼 | 언어 | 통신 |
|---|---|---|---|
| edge-gateway | Raspberry Pi (Linux) | Python 3.11+ (FastAPI) | MQTT over WSS (nginx 443 `/mqtt` → mosquitto 9001) |
| fire-detection-node | ESP32-C3 | C (ESP-IDF) | UDP → RPi |
| occupancy-node | ESP32 | C (ESP-IDF) | UDP → RPi |

### 1.5 인프라

| 구분 | 이미지/버전 |
|---|---|
| Reverse Proxy | nginx:alpine |
| PostgreSQL | postgres:16-alpine |
| MongoDB | mongo:7 |
| RabbitMQ | rabbitmq:3.13-management-alpine |
| MQTT Broker | eclipse-mosquitto:2 |
| MLflow | ghcr.io/mlflow/mlflow:v2.18.0 |
| TLS | Let's Encrypt (certbot/certbot) |

### 1.6 IDE

- 저장소에 IDE 설정(`.idea/`, `.vscode/`)이 커밋되어 있지 않습니다. 팀 표준 IDE는 별도 합의 사항이며, 본 프로젝트는 IDE 종속 설정 없이 빌드됩니다.
- 권장: IntelliJ IDEA (Kotlin/Gradle), VS Code (Front/Python).

---

## 2. 빌드 시 환경 변수

### 2.1 Backend 환경 변수

프로필: `SPRING_PROFILES_ACTIVE` (`local` / `prod`). 정의 파일은 §5 참고.

| 환경 변수 | 용도 | 로컬 기본값 | 프로덕션 |
|---|---|---|---|
| `SPRING_PROFILES_ACTIVE` | 활성 프로필 | `local` | `prod` |
| `POSTGRES_HOST` | PostgreSQL 호스트 | `localhost` | `postgres` |
| `POSTGRES_PORT` | 포트 | `5432` | `5432` |
| `POSTGRES_DB` | DB명 | `hereo` | `hereo` |
| `POSTGRES_USER` | 사용자 | `hereo` | `hereo` |
| `POSTGRES_PASSWORD` | 비밀번호 | `hereo` | **CI/CD 변수** |
| `MONGO_HOST` / `MONGO_PORT` | MongoDB | `localhost` / `27017` | `mongo` / `27017` |
| `MONGO_DB` / `MONGO_USER` | | `hereo` / `hereo` | `hereo` / `hereo` |
| `MONGO_PASSWORD` | | `hereo` | **CI/CD 변수** |
| `RABBITMQ_HOST` / `RABBITMQ_PORT` | RabbitMQ | `localhost` / `5672` | `rabbitmq` / `5672` |
| `RABBITMQ_VHOST` / `RABBITMQ_USER` | | `/` / `hereo` | `/` / `hereo` |
| `RABBITMQ_PASSWORD` | | `hereo` | **CI/CD 변수** |
| `AWS_REGION` | S3 리전 | `ap-northeast-2` | `ap-northeast-2` |
| `AWS_ACCESS_KEY` / `AWS_SECRET_KEY` | S3 자격증명 | (빈 값) | **CI/CD 변수** |
| `AWS_S3_BUCKET` | 버킷 | `hereo-floor-plans-local` | `hereo-floor-plans-708789309353-ap-northeast-2-an` |
| `MQTT_HOST` / `MQTT_PORT` | MQTT | `localhost` / `1883` | `mosquitto` / `1883` |
| `MQTT_CLIENT_ID` | | `hereo-backend-local` | `hereo-backend` |
| `MQTT_USER` / `MQTT_PASSWORD` | | (빈 값, 익명) | (운영 정책에 따름) |
| `OCR_DISPATCH_MODE` | OCR 디스패치 | `MQ` | `MQ` |
| `OCR_FASTAPI_BASE_URL` | OCR 서비스 | `http://localhost:8010` | |
| `OCR_FASTAPI_TIMEOUT_MILLIS` | 타임아웃 | `3000` | |
| `OCR_FASTAPI_FALLBACK_TO_MQ` | MQ 폴백 | `true` | |

### 2.2 Frontend 환경 변수 (Vite `VITE_` 프리픽스)

런타임 검증 위치: `front/src/lib/env.ts` (세 변수 모두 필수).

| 환경 변수 | 용도 | 로컬 예시 | 프로덕션 |
|---|---|---|---|
| `VITE_API_BASE_URL` | REST API 엔드포인트(끝 슬래시 없음) | `http://localhost:8080/api/v1` | `https://k14a206.p.ssafy.io/api/v1` |
| `VITE_WS_URL` | STOMP(SockJS) WebSocket | `wss://k14a206.p.ssafy.io/ws` | `https://k14a206.p.ssafy.io/ws` |
| `VITE_USE_MOCK` | MSW + mock STOMP 사용 여부 | `false` | `false` |

> 프론트는 빌드 타임에 값이 주입됩니다. Docker 빌드 시 `--build-arg`로 전달 (§4.3).

### 2.3 인프라/배포 환경 변수 (루트 `.env`)

`.env.example` 참고. 배포 시 GitLab CI/CD 변수로 실제 값 주입.

| 변수 | 용도 |
|---|---|
| `DOCKER_HUB_USER` / `DOCKER_HUB_PASSWORD` | Docker Hub 로그인/푸시 |
| `BACKEND_IMAGE` / `FRONTEND_IMAGE` / `TAG` | 이미지 이름/태그 |
| `EC2_HOST` | 배포 도메인 (`k14a206.p.ssafy.io`) |
| `POSTGRES_*` / `MONGO_*` / `RABBITMQ_*` / `AWS_*` | 위 §2.1과 동일 (실제 비밀값) |

---

## 3. 데이터베이스

| DB | 버전 | 용도 | 접속(로컬 기본) | 스키마 관리 |
|---|---|---|---|---|
| **PostgreSQL** | 16 | 핵심 엔티티(건물/세대/인시던트/스냅샷 등) | `localhost:5432/hereo`, `hereo/hereo` | **Flyway** (`db/migration/V1~V5`, `ddl-auto: none`, `baseline-on-migrate: true`) |
| **MongoDB** | 7 | 도면 폴리곤/레이아웃(현재는 RMQ 메시지로 이전, 하위호환 유지) | `mongodb://hereo:hereo@localhost:27017/hereo?authSource=admin` | 스키마리스 |

- 드라이버: `org.postgresql.Driver`
- HikariCP 풀(프로덕션): max 30, min idle 10, connection-timeout 3s, idle-timeout 10m, max-lifetime 30m
- **DB 덤프 파일**: `exec/db/` 폴더 참고 (별도 `exec/db/README.md`에 덤프/복원 절차)

---

## 4. 빌드 방법

### 4.1 사전 준비 (로컬 인프라 기동)

```bash
# 저장소 루트에서 — 로컬 개발용 인프라(Postgres/Mongo/RabbitMQ/Mosquitto) 기동
docker compose -f docker-compose.local.yml up -d
```

### 4.2 Backend

```bash
cd backend
./gradlew build -x test                                  # 빌드(테스트 제외)
./gradlew bootRun --args='--spring.profiles.active=local' # 로컬 실행
# 또는 운영용 jar
./gradlew bootJar -x test --no-daemon                    # build/libs/*.jar
```

### 4.3 Frontend

```bash
cd front
npm install
npm run dev      # 개발 서버
npm run build    # 프로덕션 빌드 → dist/
```

### 4.4 Docker 이미지 빌드

```bash
# Backend (멀티스테이지: temurin 21 → jre 21)
docker build -t hereo-backend:latest ./backend

# Frontend (멀티스테이지: node:22 → nginx:alpine), 빌드 타임 env 주입
docker build \
  --build-arg VITE_API_BASE_URL=https://k14a206.p.ssafy.io/api/v1 \
  --build-arg VITE_WS_URL=https://k14a206.p.ssafy.io/ws \
  --build-arg VITE_USE_MOCK=false \
  -t hereo-frontend:latest ./front
```

---

## 5. 배포 방법 및 특이사항

### 5.1 구성 (docker-compose.yml)

서비스: `nginx`, `certbot`, `backend`, `frontend`, `postgres`, `mongo`, `rabbitmq`, `mosquitto`, `mlflow`

### 5.2 Nginx 라우팅 (`nginx/nginx.conf`)

| 경로 | 업스트림 | 인증 |
|---|---|---|
| `/` | frontend:80 | 없음 |
| `/api/`, `/actuator/` | backend:8080 | 없음 |
| `/ws/` | backend:8080 (WSS) | 없음 |
| `/mqtt` | mosquitto:9001 (WSS) | 없음 |
| `/rabbitmq-ws/` | rabbitmq:15674 (Web-STOMP) | 없음 |
| `/rabbitmq-mgmt/` | rabbitmq:15672 | basic-auth (`.htpasswd`) |
| `/mlflow/` | mlflow:5000 | basic-auth (`.htpasswd`) |

- TLS: Let's Encrypt(certbot 자동 갱신, 12h 주기), `client_max_body_size 50M`

### 5.3 CI/CD (`.gitlab-ci.yml`)

- 스테이지: **build**(MR/dev/main) → **deploy**(main 한정)
- 흐름: Docker 이미지 빌드 → Docker Hub 푸시 → EC2 SSH 접속 → 설정 파일 복사 → `.env`/`.htpasswd` 생성 → 컨테이너 기동 → `backend:8080/actuator/health` 헬스체크 → nginx/certbot 기동 → dangling 이미지 정리
- EC2 초기 셋업: `scripts/ec2-setup.sh` (Docker, docker-compose-plugin, GitLab Runner 설치)

### 5.4 수동 재배포

```bash
ssh ubuntu@k14a206.p.ssafy.io
cd ~/app
docker compose pull backend frontend
docker compose up -d --no-deps backend frontend
docker compose up -d nginx certbot
```

### 5.5 배포 특이사항

- **프론트는 빌드 타임 env 주입** → 도메인/엔드포인트 변경 시 프론트 이미지 재빌드 필요.
- **Flyway 마이그레이션**이 백엔드 기동 시 자동 적용 → 신규 환경은 빈 PostgreSQL에 자동 스키마 생성.
- **Mosquitto는 현재 익명 접속 허용**(`allow_anonymous true`) — 운영 전 password_file 인증 전환 권장.
- **MongoDB는 현재 미사용**(폴리곤 데이터가 RMQ 메시지로 이전)이나 컨테이너는 하위호환 위해 유지.
- DB 포트(5432/27017)는 docker 네트워크 내부 통신용 — 외부 노출은 EC2 보안그룹/방화벽으로 차단 권장.

---

## 6. 주요 계정·프로퍼티 정의 파일 목록

| 파일 | 내용 |
|---|---|
| `backend/src/main/resources/application.yml` | 공통 설정(서버 포트 등) |
| `backend/src/main/resources/application-local.yml` | 로컬 기본 계정값(하드코딩: postgres/mongo/rabbitmq `hereo/hereo`) |
| `backend/src/main/resources/application-prod.yml` | 운영 설정(전부 환경 변수 주입) |
| `backend/src/main/resources/db/migration/` | Flyway 스키마 마이그레이션(V1~V5) |
| `front/.env.example`, `front/.env.local` | 프론트 `VITE_` 변수 |
| `front/src/lib/env.ts` | 프론트 env 런타임 검증 |
| `.env.example` (루트) | 배포용 env 구조(실값은 GitLab CI/CD 변수) |
| `docker-compose.yml` / `docker-compose.local.yml` | 운영/로컬 인프라 정의 |
| `nginx/nginx.conf`, `nginx/.htpasswd` | 리버스 프록시, basic-auth |
| `rabbitmq/rabbitmq.conf`, `rabbitmq/definitions.json`, `rabbitmq/enabled_plugins` | RabbitMQ 설정/토폴로지 |
| `mosquitto/config/mosquitto.conf` | MQTT 브로커 설정 |

> ⚠️ 실제 비밀번호/키는 저장소에 커밋하지 않으며 **GitLab 프로젝트 → Settings → CI/CD → Variables**에서 관리합니다. 평가용 실계정 정보가 필요하면 본 문서 또는 별도 비공개 채널로 전달하세요.
