# Phase 4-3: 환경 설정 가이드 (베이스라인)

> **상태**: 베이스라인 (04/08) — 부품 도착 후 실측 검증 필요

---

## 1. ESP32 펌웨어 환경 (임베디드팀)

```
IDE:        VS Code + PlatformIO (또는 ESP-IDF CLI)
SDK:        ESP-IDF v5.4
언어:       C
보드:       ESP32-S3-DevKitC-1U-N8R8

설치:
  1. ESP-IDF v5.4 설치 (Espressif 공식 installer)
  2. VS Code + ESP-IDF Extension 설치
  3. USB 드라이버 확인 (CP2102/CH340)
  4. 보드 연결 → COM 포트 확인
  5. hello_world 예제 빌드 → 플래시 → 시리얼 모니터

CSI 활성화:
  sdkconfig 수정:
    CONFIG_ESP_WIFI_CSI_SUPPORT=y
    CONFIG_ESP_WIFI_FTM_ENABLE=y  (FTM 활성화)

참조 코드:
  - firmware/esp32-csi-node/ (기존 펌웨어)
  - github.com/espressif/esp-csi (공식 CSI 예제)
```

## 2. 백엔드 환경 (Java팀)

```
IDE:        IntelliJ IDEA
JDK:        Java 17+
Framework:  Spring Boot 3.x
Build:      Gradle
DB:         MySQL 8.0

설치:
  1. JDK 17 설치
  2. IntelliJ 설치 + Spring Initializr
  3. MySQL 설치 + 스키마 생성
  4. Spring Boot + WebSocket + JPA 의존성
  5. application.yml 설정

주요 의존성:
  - spring-boot-starter-websocket
  - spring-boot-starter-data-jpa
  - mysql-connector-j
  - spring-boot-starter-amqp (RabbitMQ, 필요 시)
```

## 3. 프론트엔드 환경 (Java팀/프론트 담당)

```
IDE:        VS Code
Runtime:    Node.js 20+
Framework:  React 18
3D:         Three.js r160
Build:      Vite

설치:
  1. Node.js 20 LTS 설치
  2. npx create-vite@latest ruview-dashboard --template react-ts
  3. npm install three @types/three
  4. npm install recharts (차트)

참조 코드:
  - ui/observatory.html (기존 Three.js 코드)
  - ui/observatory/js/ (모듈들)
```

## 4. 데이터/AI 환경 (AI팀)

```
IDE:        VS Code + Jupyter Notebook
Runtime:    Python 3.11+
환경:       venv 또는 conda

설치:
  1. Python 3.11 설치
  2. python -m venv venv
  3. pip install numpy scipy matplotlib scikit-learn
  4. pip install fastapi uvicorn (내부 서비스용)
  5. pip install jupyter (분석용)

선택:
  - pip install torch (GPU 서버에서, 도전 목표)
```

## 5. Docker (선택)

```
서버 배포용:
  - docker-compose.yml: MySQL + Java Spring + Python FastAPI
  - 현장 노트북에서 docker-compose up 한 번으로 서버 시작
  → 개발 후반에 구성
```
