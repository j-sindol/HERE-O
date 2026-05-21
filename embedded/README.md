<div align="center">

# 📡 HERE:O — Embedded & Edge

**실내 점유 추정 · 화재 이벤트 감지 · 엣지 수집/전달**

화재·긴급 구조 상황에서 건물 내 재실 여부·위치·생존 징후를 감지하는 임베디드/엣지 시스템.

<br/>

![ESP-IDF](https://img.shields.io/badge/ESP--IDF-v5.x-E7352C?style=flat-square&logo=espressif&logoColor=white)
![ESP32-S3](https://img.shields.io/badge/ESP32--S3-Occupancy-000000?style=flat-square&logo=espressif&logoColor=white)
![ESP32-C3](https://img.shields.io/badge/ESP32--C3-Fire-000000?style=flat-square&logo=espressif&logoColor=white)
![Raspberry Pi](https://img.shields.io/badge/Raspberry_Pi-Gateway-A22846?style=flat-square&logo=raspberrypi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)

</div>

---

## 📂 1. Directory Structure

```text
embedded/
├── edge-gateway/         # Raspberry Pi 게이트웨이 (Python)
├── occupancy-node/       # ESP32-S3 점유 추정 노드 (TX/RX)
├── fire-detection-node/  # ESP32-C3 화재 감지 노드
├── shared/               # 공통 문서/유틸
└── docs/                 # 하드웨어/온보딩 문서
```

## 🧩 2. 구성 요소 역할

| 폴더 | 하드웨어/런타임 | 역할 |
|---|---|---|
| `edge-gateway` | Raspberry Pi, Python 3.11+ | ESP UDP 수집, 노드 페어링, 상태 추적, MQTT/WS 업링크 |
| `occupancy-node` | ESP32-S3, ESP-IDF | TX/RX 역할 전환 기반 CSI 수집 및 점유 추정 입력 생성 |
| `fire-detection-node` | ESP32-C3, ESP-IDF | 온도/가스 센서 기반 화재 이벤트 감지 및 전송 |
| `docs` | 문서 | 하드웨어 구성도, 온보딩 절차 |

## 🛠 3. 임베디드 진행 내용

| 항목 | 진행 내용 |
|---|---|
| 네트워크 분리 | `wlan0`(ESP AP) / `eth0`(백엔드 통신) 분리 운영 |
| 페어링 모델 | `esp_num` 기준 1회 등록 후 재부팅/역할 전환에도 매핑 유지 |
| 역할 전환 안정화 | TX 이탈 시 RX 승격 및 복귀 제어 로직 정비 |
| 수집/전달 파이프라인 | UDP CSI 수집 → 전처리 → MQTT 업링크 경로 정리 |
| Baseline 수집 | Baseline 모드에서 세션 단위 원시 CSI 기록 및 업로드 지원 |

## 🔌 4. 프로토콜/통신 구조

### 4.1 Device-Device (ESP ↔ Gateway)

- 전송 매체: UDP Broadcast/Unicast
- 핵심 목적: 노드 discovery, CSI 프레임 업링크, 역할 제어 연동
- 기본 참조 포트: `9000`, `5001` (운영 설정 기준)
- 참조 문서: [../docs/protocols/device-device-spec.md](../docs/protocols/device-device-spec.md)

### 4.2 Device-Server (Gateway/Fire Node ↔ Backend)

- 전송 매체: MQTT, WebSocket(STOMP), REST
- 핵심 목적: 점유 상태/화재 이벤트 전달, 제어 명령 수신, 관제 실시간 반영
- 브로커 경로: Mosquitto(MQTT), RabbitMQ(STOMP/RMQ 연계)
- 참조 문서: [../docs/protocols/device-server-spec.md](../docs/protocols/device-server-spec.md)

### 4.3 메시지 흐름 요약

```text
Occupancy TX/RX -> (UDP CSI) -> Edge Gateway
Edge Gateway -> (MQTT) -> Backend
Fire Node -> (UDP/MQTT 경유) -> Backend Incident
Backend -> (STOMP/WebSocket) -> Front 관제 UI
```

## 🖼 5. HW 다이어그램

![Embedded HW Diagram](docs/hw-diagram.png)

- 상세 설명 문서: [docs/hw-diagram.md](docs/hw-diagram.md)

## 🚀 6. 빠른 시작

1. 온보딩 문서 확인: [docs/setup-notes.md](docs/setup-notes.md)
2. Gateway 실행: [edge-gateway/README.md](edge-gateway/README.md)
3. Occupancy 노드 빌드/플래시: [occupancy-node/README.md](occupancy-node/README.md)
4. Fire 노드 빌드/플래시: [fire-detection-node/README.md](fire-detection-node/README.md)

## 🔗 7. 관련 명세

- Device-Device: [../docs/protocols/device-device-spec.md](../docs/protocols/device-device-spec.md)
- Device-Server: [../docs/protocols/device-server-spec.md](../docs/protocols/device-server-spec.md)
- ESP 플래시 가이드: [../docs/guides/esp-flash-test-guide.md](../docs/guides/esp-flash-test-guide.md)

## 👥 8. 담당자

| 이름 | 담당 |
|---|---|
| 박수민 | fire-detect-node 및 데이터 전송 파이프라인 구축, 회로 납땜 및 onShape |
| 장유진 | edge-gateway 통신 및 esp 안정화 로직 구현, occupancy-node 페어링 및 raw csi 전송 로직, 회로 구성 |
| 이준영 | 회로 구성 및 납땜, baseline learning 안정성 향상을 위한 통신 안정화 |
| 이경민 | 회로 납땜 및 ESP 세팅 및 초기 테스트 진행 |
