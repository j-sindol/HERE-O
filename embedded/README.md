# EMB — Embedded & Edge Gateway

화재·긴급 구조 상황에서 건물 내 재실 여부·위치·생존 징후를 감지하는 임베디드 시스템.

---

## 폴더 구조

```
EMB/
├── occupancy-node/          # ESP32-S3: WiFi CSI 기반 재실 감지 노드
│   └── src/
│       ├── csi-measurement/     # WiFi CSI 수집 및 진폭·위상 처리
│       ├── signal-transceiver/  # Tx/Rx 스위칭 제어
│       ├── node-sync/           # 802.11 헤더 기반 다중 노드 동기화
│       ├── baseline-storage/    # 평시 베이스라인 NVS 저장·로드
│       ├── data-uplink/         # UDP 패킷 생성·전송
│       └── config/
│
├── fire-detection-node/     # ESP32-C3: 온도·가스 센서 기반 화재 감지 노드
│   └── src/
│       ├── env-sensing/
│       │   ├── ds18b20/         # 온도 센서 드라이버 (OneWire)
│       │   └── mq2/             # 가스·연기 센서 드라이버 (ADC)
│       ├── fire-detection/      # 임계값 기반 화재 이벤트 판단
│       ├── event-uplink/        # 화재 이벤트 UDP 즉시 전송
│       └── config/
│
├── edge-gateway/            # Raspberry Pi: 데이터 수집·전처리·서버 전달
│   └── src/
│       ├── node-data-collector/ # ESP32 노드 UDP 수신·파싱
│       ├── csi-preprocessor/    # 패킷 정렬 및 1차 전처리
│       ├── server-uplink/       # MQTT로 EC2 서버 전송
│       ├── offline-buffer/      # 네트워크 단절 시 로컬 버퍼링
│       ├── edge-inference/      # Edge AI 추론 실행
│       └── config/
│
├── shared/                  # 공통 패킷 포맷·프로토콜 정의
├── docs/                    # 하드웨어 배선도·설치·배포 가이드
└── .gitignore
```

---

## 구성 요소 요약

| 구성 요소 | 하드웨어 | 핵심 역할 |
|---|---|---|
| `occupancy-node` | ESP32-S3 | WiFi CSI 송수신 → 재실 여부 감지 → UDP 전송 |
| `fire-detection-node` | ESP32-C3 | 온도·가스 수집 → 임계값 초과 시 화재 이벤트 전송 |
| `edge-gateway` | Raspberry Pi | ESP 노드 수집·정렬·Edge AI → MQTT 서버 전달 |

> `occupancy-node`와 `fire-detection-node`는 독립 MCU로 분리되어 서로 간섭 없이 동작한다.

---

## 통신 흐름

```
ESP32-S3 (CSI) ──┐
                 ├──(UDP)──▶ Raspberry Pi ──(MQTT)──▶ EC2 서버
ESP32-C3 (Fire) ─┘
```

---

## 개발 환경

| 구성 요소 | 언어 | 빌드 도구 |
|---|---|---|
| occupancy-node | C/C++ | ESP-IDF v5.x, PlatformIO |
| fire-detection-node | C/C++ | ESP-IDF v5.x, PlatformIO |
| edge-gateway | Python 3.11+ | pip |
