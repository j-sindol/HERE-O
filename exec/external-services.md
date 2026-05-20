# 외부 서비스 정보 (포팅 매뉴얼)

> S14P31A206 — HERE:O 화재·구조 모니터링 시스템
> 프로젝트에서 사용하는 외부 서비스의 가입 및 활용에 필요한 정보를 정리한 문서입니다.

---

## 0. 요약

| 서비스 | 용도 | 가입/제공자 | 자격증명 위치 |
|---|---|---|---|
| AWS S3 | 도면 이미지 저장 / presigned URL | AWS | GitLab CI/CD 변수 (`AWS_*`) |
| RabbitMQ | OCR·baseline 작업 메시지 큐 | 자체 호스팅(Docker) | `application-*.yml` / `.env` |
| MQTT (Mosquitto) | 임베디드 디바이스 통신 | 자체 호스팅(Docker) | `application-*.yml` / `.env` |
| MLflow | ML 실험·모델 추적 | 자체 호스팅(Docker) | nginx basic-auth |
| Let's Encrypt | SSL/TLS 인증서 | Let's Encrypt | 자동(certbot), 자격증명 불필요 |
| Docker Hub | 컨테이너 이미지 레지스트리 | Docker Hub | GitLab CI/CD 변수 |
| SSAFY 도메인/EC2 | 배포 호스트 | SSAFY | `EC2_HOST`, `EC2_SSH_KEY` |

> **소셜 로그인 / OAuth(Google·Kakao·Naver), Photon Cloud, 외부 코드 컴파일 서비스는 사용하지 않습니다.** (인증 자체가 없는 내부 관제 시스템)

---

## 1. AWS S3 — 도면 이미지 저장소

- **용도**: 층/세대 도면 원본 PNG, display overlay PNG, zone_index 마스크 PNG 저장. UI는 presigned GET URL로 다운로드.
- **가입**: AWS 콘솔에서 계정 생성 → IAM 사용자 발급(S3 접근 권한) → S3 버킷 생성.
- **리전**: `ap-northeast-2` (서울)
- **버킷**:
  - 운영: `hereo-floor-plans-708789309353-ap-northeast-2-an`
  - 로컬: `hereo-floor-plans-local`
- **필요 정보(환경 변수)**: `AWS_REGION`, `AWS_ACCESS_KEY`, `AWS_SECRET_KEY`, `AWS_S3_BUCKET`
- **설정 위치**:
  - Backend: `backend/src/main/resources/application-local.yml` / `application-prod.yml` (`aws:` 블록)
  - AI: `ai/.env.example` (S3 업로드용 boto3 자격증명)
- **presigned URL 만료**: PUT 300초, GET 604800초(7일)
- **IAM 권한**: 최소 `s3:GetObject`, `s3:PutObject` (버킷 한정)
- **주의(CORS)**: 브라우저가 `zone_index.png`를 canvas로 읽어 zone hit-test를 하므로, **S3 버킷 CORS에 프론트 origin 허용 필요**. 미설정 시 로컬(`localhost:5173`)에서 도면 클릭 판정이 CORS로 실패함.

---

## 2. RabbitMQ — 메시지 큐

- **용도**: 백엔드 ↔ GPU 워커(AI) 간 OCR/baseline 작업 분배 및 결과 수신.
- **호스팅**: 자체(Docker, `rabbitmq:3.13-management-alpine`)
- **포트**:
  - AMQP `5672` (백엔드 ↔ 브로커, docker 내부)
  - Management UI `15672` (nginx `/rabbitmq-mgmt/`, basic-auth)
  - Web-STOMP `15674` (외부 GPU 워커, nginx `/rabbitmq-ws/` WSS)
- **필요 정보**: `RABBITMQ_HOST`, `RABBITMQ_PORT`, `RABBITMQ_VHOST`(`/`), `RABBITMQ_USER`, `RABBITMQ_PASSWORD`
- **토폴로지**: `rabbitmq/definitions.json` (부팅 시 로드)
  - 익스체인지: `hereo.direct`, `hereo.dlx`
  - DLQ 큐: `ocr.request.dlq`, `ocr.result.dlq`, `baseline.compute.dlq`, `baseline.result.dlq` 등
- **외부 GPU 워커 접속(WSS)**: `ai/.env.example`의 `WSS_HOST`, `WSS_PORT`, `WSS_PATH`, `WSS_USE_SSL`, `WSS_USER`, `WSS_PASSWORD`, `WSS_VHOST`
- **플러그인**: management, web-stomp, stomp (`rabbitmq/enabled_plugins`)

---

## 3. MQTT (Mosquitto) — 임베디드 디바이스 통신

- **용도**: Raspberry Pi(edge-gateway) / ESP32 디바이스의 CSI·화재 센서 데이터 송수신.
- **호스팅**: 자체(Docker, `eclipse-mosquitto:2`)
- **포트**:
  - MQTT `1883` (백엔드 ↔ 브로커, docker 내부)
  - WebSocket `9001` (외부 RPi, nginx `/mqtt` WSS)
- **필요 정보**: `MQTT_HOST`, `MQTT_PORT`, `MQTT_CLIENT_ID`, `MQTT_USER`(옵션), `MQTT_PASSWORD`(옵션)
- **설정**: `mosquitto/config/mosquitto.conf`
- **인증**: 현재 `allow_anonymous true` (운영 전 password_file 인증 전환 권장)

---

## 4. MLflow — ML 실험·모델 추적

- **용도**: occupancy 모델 학습 메트릭/아티팩트 추적·레지스트리.
- **호스팅**: 자체(Docker, `ghcr.io/mlflow/mlflow:v2.18.0`)
- **접근**: nginx `/mlflow/` (443, basic-auth `.htpasswd`)
- **내부**: `http://mlflow:5000`, backend-store SQLite(`/mlflow/mlflow.db`), 아티팩트(`/mlflow/artifacts`)
- **필요 정보**: nginx basic-auth 계정(`.htpasswd`, 배포 시 생성)

---

## 5. Let's Encrypt — SSL/TLS 인증서

- **용도**: 도메인 HTTPS 인증서 자동 발급·갱신.
- **제공자**: Let's Encrypt (certbot 컨테이너)
- **필요 정보**: `EC2_HOST`(도메인) 만 있으면 됨. 별도 자격증명 불필요.
- **갱신**: 12시간 주기 시도, 만료 30일 이내일 때 실제 갱신.
- **볼륨**: `certbot_www`, `certbot_conf`

---

## 6. Docker Hub — 컨테이너 이미지 레지스트리

- **용도**: CI에서 빌드한 backend/frontend 이미지 푸시·배포.
- **가입**: hub.docker.com 계정 생성.
- **필요 정보**: `DOCKER_HUB_USER`, `DOCKER_HUB_PASSWORD` (GitLab CI/CD 변수)
- **이미지**: `${DOCKER_HUB_USER}/hereo-backend`, `${DOCKER_HUB_USER}/hereo-frontend`

---

## 7. SSAFY 도메인 / EC2 — 배포 호스트

- **용도**: 운영 서버(Ubuntu EC2) + SSAFY 발급 도메인.
- **도메인**: `k14a206.p.ssafy.io`
- **필요 정보(CI/CD 변수)**: `EC2_HOST`, `EC2_SSH_KEY`(SSH 개인키), 접속 계정 `ubuntu`
- **초기 셋업**: `scripts/ec2-setup.sh` (Docker, docker-compose-plugin, GitLab Runner, 포트 22/80 개방)

---

## 8. 자격증명 관리 원칙

- 실제 키·비밀번호는 **저장소에 커밋하지 않습니다.**
- 운영 값은 **GitLab 프로젝트 → Settings → CI/CD → Variables**에 보관하고, 배포 시 `.env`/`.htpasswd`로 주입합니다.
- 로컬 개발 기본값(`hereo/hereo` 등)은 `application-local.yml`에만 존재하며 운영과 분리되어 있습니다.
