# EMB — Embedded & Edge Gateway

화재·긴급 구조 상황에서 건물 내 재실 여부·위치·생존 징후를 감지하는 임베디드 시스템.

## Related Docs

- `../docs/esp-flash-test-guide.md`
  - ESP32-S3 / ESP32-C3 빌드, 플래시, 모니터, 기본 테스트 절차
- `../docs/device-device-spec.md`
  - occupancy node와 edge gateway 사이의 D2D 통신 명세
- `../docs/device-server-spec.md`
  - gateway / fire node와 서버 사이의 MQTT, WebSocket 통신 명세

---

## 폴더 구조

```
EMB/
├── occupancy-node/              # ESP32-S3: WiFi CSI 기반 재실 감지 노드
│   ├── tx/                      # 신호 송신 노드 펌웨어
│   │   └── src/
│   │       ├── signal-transmitter/  # WiFi 패킷 주기적 송신
│   │       ├── node-sync/           # seq_num 생성·관리
│   │       └── config/
│   ├── rx/                      # CSI 수신·측정 노드 펌웨어
│   │   └── src/
│   │       ├── csi-measurement/     # CSI 수집·진폭·위상 처리
│   │       ├── baseline-storage/    # 평시 베이스라인 NVS 저장·로드
│   │       ├── node-sync/           # 802.11 헤더 기반 패킷 정렬
│   │       ├── data-uplink/         # UDP로 Raspberry Pi 전송
│   │       └── config/
│   └── shared/                  # tx·rx 공통 설정
│       └── config/
│
├── fire-detection-node/         # ESP32-C3: 온도·가스 센서 기반 화재 감지 노드
│   └── src/
│       ├── env-sensing/
│       │   ├── ds18b20/             # 온도 센서 드라이버 (OneWire)
│       │   └── mq2/                 # 가스·연기 센서 드라이버 (ADC)
│       ├── fire-detection/          # 임계값 기반 화재 이벤트 판단
│       ├── event-uplink/            # 화재 이벤트 UDP 즉시 전송
│       └── config/
│
├── edge-gateway/                # Raspberry Pi: 데이터 수집·전처리·서버 전달
│   └── src/
│       ├── node-data-collector/     # ESP32 노드 UDP 수신·파싱
│       ├── csi-preprocessor/        # 패킷 정렬 및 1차 전처리
│       ├── server-uplink/           # MQTT로 EC2 서버 전송
│       ├── offline-buffer/          # 네트워크 단절 시 로컬 버퍼링
│       ├── edge-inference/          # Edge AI 추론 실행
│       └── config/
│
├── shared/                      # 노드·게이트웨이 간 공통 패킷 포맷·프로토콜 정의
│   └── protocol/
├── docs/                        # 하드웨어 배선도·설치·배포 가이드
└── .gitignore
```

---

## 구성 요소 요약

| 구성 요소 | 하드웨어 | 핵심 역할 |
|---|---|---|
| `occupancy-node/tx` | ESP32-S3 | WiFi 패킷 송신 → CSI 측정 환경 생성 |
| `occupancy-node/rx` | ESP32-S3 | CSI 수집·처리 → 재실 여부 판단 → UDP 전송 |
| `fire-detection-node` | ESP32-C3 | 온도·가스 수집 → 화재 이벤트 즉시 전송 |
| `edge-gateway` | Raspberry Pi | ESP 노드 수집·정렬·Edge AI → MQTT 서버 전달 |

> `occupancy-node`와 `fire-detection-node`는 독립 MCU로 분리되어 서로 간섭 없이 동작한다.

---

## 통신 흐름

```
ESP32-S3 tx ──(WiFi CSI)──▶ ESP32-S3 rx ──┐
                                            ├──(UDP)──▶ Raspberry Pi ──(MQTT)──▶ EC2 서버
ESP32-C3 (Fire Event) ─────────────────────┘
```

---

## 개발 환경

| 구성 요소 | 언어 | 빌드 도구 |
|---|---|---|
| occupancy-node (tx/rx) | C/C++ | ESP-IDF v5.x, PlatformIO |
| fire-detection-node | C/C++ | ESP-IDF v5.x, PlatformIO |
| edge-gateway | Python 3.11+ | pip |
