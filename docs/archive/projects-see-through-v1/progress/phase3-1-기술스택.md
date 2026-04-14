# Phase 3-1: 서버 기술 스택 확정

> **상태**: 확정 (04/08)

---

## 최종 기술 스택

| 영역 | 기술 | 비고 |
|------|------|------|
| 백엔드 | **Java Spring Boot** | Java 2명 활용, REST API + WebSocket |
| DB | **MySQL** | 세션, 노드, 감지 이벤트, 로그 |
| 데이터분석/신호처리 | **Python (numpy, scipy, matplotlib)** | CSI 전처리, FFT, 영역 감지 |
| 프론트엔드 | **React (웹) + PWA** | 웹 개발 → PWA/Capacitor로 앱 변환 |
| 3D 시각화 | **Three.js** | 영역 히트맵, 인원 마커, 실시간 |
| 실시간 통신 | **WebSocket** | Spring WebSocket ↔ React |
| 메시지 큐 | **RabbitMQ** | Java ↔ Python 간 통신 (아키텍처 확정 후 최종 결정) |
| AI/ML | **scikit-learn (기본) + PyTorch (선택)** | MVP는 규칙 기반, 도전 시 ML |
| WiFi 모듈 제어 | **ESP-IDF (C) / PlatformIO** | CSI/FTM API가 ESP-IDF 네이티브 |

---

## 역할별 기술 매핑

| 역할 (2명씩) | 담당 기술 | 작업 |
|-------------|----------|------|
| **임베디드** | ESP-IDF (C), PlatformIO | CSI 수집, FTM, TDMA 메시, 펌웨어 |
| **Java** | Spring Boot, React, Three.js, WebSocket | API 서버, 대시보드 UI, 3D 시각화 |
| **데이터/AI** | Python (numpy, scipy, scikit-learn) | 신호 전처리, 영역 감지, 호흡 분석, 벤치마크 |

---

## 아키텍처 통신 흐름

```
ESP32 노드 (C)
  │
  │ TCP/UDP (CSI 프레임, 470B × 20Hz)
  ↓
Java Spring Boot (API 서버)
  │
  ├── WebSocket → React + Three.js (프론트엔드)
  │                 → 3D 영역 히트맵 실시간 업데이트
  │
  ├── RabbitMQ (또는 REST) → Python 신호처리 서비스
  │                           → 전처리, FFT, 영역 감지
  │                           → 결과를 Java로 반환
  │
  └── MySQL → 세션, 노드 상태, 감지 이벤트 저장
```

---

## 주요 결정 근거

### React (웹) + PWA, React Native 아님

```
결정: React (웹)으로 개발 → PWA 또는 Capacitor로 앱 변환
기각: React Native

이유:
  - Three.js는 웹 브라우저(WebGL) 기반
  - React Native에서 Three.js 직접 구동 불가 (expo-three 래퍼 필요 → 복잡+성능저하)
  - React (웹) → PWA: manifest.json + service worker 추가만으로 앱 설치 가능
  - 태블릿(Galaxy S9 FE+)에서 브라우저로 접속하거나 PWA 설치
```

### ESP-IDF, Arduino IDE 아님

```
결정: ESP-IDF (C) 또는 PlatformIO + ESP-IDF 프레임워크
기각: Arduino IDE

이유:
  - CSI API (esp_wifi_set_csi_config, esp_wifi_set_csi_rx_cb) = ESP-IDF 네이티브
  - FTM API (esp_wifi_ftm_initiate_session) = ESP-IDF 네이티브
  - Arduino IDE에서 호출 가능하지만 설정 복잡, 커뮤니티 예제 대부분 ESP-IDF
  - PlatformIO 사용 시 VS Code에서 Arduino처럼 개발 가능 + ESP-IDF 완전 지원
```

### scikit-learn 기본, PyTorch 선택

```
결정: MVP는 scikit-learn / 규칙 기반, 도전 시 PyTorch
이유:
  - MVP 기능 (존재 감지, 움직임 분류, 호흡, 영역 감지) = 규칙 기반 + 신호처리
  - PyTorch가 필요한 기능 = 도전 목표 (자세 3분류, 사전 동작)
  - GPU 서버 확보했으니 필요 시 사용 가능
```

### MATLAB 제거

```
결정: Python (numpy, scipy, matplotlib)으로 통일
기각: MATLAB

이유:
  - 라이선스 비용/관리
  - 서버 배포 시 MATLAB Runtime 필요
  - Python으로 동일 기능 가능
  - Jupyter Notebook으로 시각화+프로토타이핑 대체
```

### RabbitMQ — 조건부

```
결정: Java ↔ Python 분리 아키텍처 시 유지
조건: Python을 별도 서비스로 운영할 경우에만

대안:
  - REST API (Python FastAPI 내부 서비스): 더 단순
  - ProcessBuilder (Java에서 Python 직접 호출): 인프라 없음

  → 개발 초기에 REST로 시작, 성능 병목 시 RabbitMQ 전환 권장
```

---

## Java ↔ Python 통신 방식 (미확정)

| 옵션 | 방식 | 장점 | 단점 | 권장 시점 |
|------|------|------|------|-----------|
| A | RabbitMQ | 비동기, 확장성 | 인프라 복잡 | 성능 필요 시 |
| **B** | **REST API (FastAPI)** | **단순, 디버깅 쉬움** | 동기 호출 | **개발 초기** |
| C | ProcessBuilder | 인프라 없음 | 불안정 | 비권장 |

→ **B (REST)로 시작 → 필요 시 A (RabbitMQ) 전환** 권장

---

## 미확정 사항

- [ ] React UI 라이브러리 (TailwindCSS / Material UI / Ant Design)
- [ ] MySQL 스키마 설계 (Phase 3-6에서)

---

## 이슈: Java 백엔드 필요성 재검토

> **상태**: 팀 논의 필요 (04/08 등록)

### 배경

CSI 신호처리가 Python(numpy/scipy) 필수인 상황에서, Java Spring이 "CSI 수신 → Python 호출 → 결과 전달" 중간 전달 역할만 수행하게 됨.

### 선택지

| 옵션 | 구조 | 장점 | 단점 |
|------|------|------|------|
| A: 현재 유지 | Java(API/DB) + Python(신호처리) | 기술 다양성 어필, Java팀 즉시 투입, 실서비스 아키텍처 | 통신 추가 3-5일, 디버깅 2서비스, 지연 +1-5ms |
| B: Python 통합 | Python FastAPI 단독 | 아키텍처 단순, 직결 파이프라인, 배포 간소 | Java 1명 전환 필요 |
| C: Java 내장 호출 | Java에서 Python 프로세스 호출 | 서비스 1개, 통신 없음 | 프로세스 관리 불안정 |

### 판단 기준

```
→ SSAFY 평가에서 "기술 스택 다양성"이 가산인가?
→ 팀원이 Python 전환에 동의하는가?
→ 3-5일 추가 공수를 시연 완성도에 투자하는 게 나은가?
```

### 결론: 팀 내 논의 후 결정
