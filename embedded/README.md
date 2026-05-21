# Embedded 시스템 개요

HERE:O 임베디드 영역 문서.
실내 점유 추정(Occupancy), 화재 이벤트 감지(Fire Detection), 엣지 수집/전달(Edge Gateway) 구성.

## 1. 디렉터리 구조

```text
embedded/
├── edge-gateway/         # Raspberry Pi 게이트웨이 (Python)
├── occupancy-node/       # ESP32-S3 점유 추정 노드 (TX/RX)
├── fire-detection-node/  # ESP32-C3 화재 감지 노드
├── shared/               # 공통 문서/유틸
└── docs/                 # 하드웨어/온보딩 문서
```

## 2. 구성 요소 역할

| 폴더 | 하드웨어/런타임 | 역할 |
|---|---|---|
| `edge-gateway` | Raspberry Pi, Python 3.11+ | ESP UDP 수집, 노드 페어링, 상태 추적, MQTT/WS 업링크 |
| `occupancy-node` | ESP32-S3, ESP-IDF | TX/RX 역할 전환 기반 CSI 수집 및 점유 추정 입력 생성 |
| `fire-detection-node` | ESP32-C3, ESP-IDF | 온도/가스 센서 기반 화재 이벤트 감지 및 전송 |
| `docs` | 문서 | 하드웨어 구성도, 온보딩 절차 |

## 3. 임베디드 진행 내용

| 항목 | 진행 내용 |
|---|---|
| 네트워크 분리 | `wlan0`(ESP AP) / `eth0`(백엔드 통신) 분리 운영 |
| 페어링 모델 | `esp_num` 기준 1회 등록 후 재부팅/역할 전환에도 매핑 유지 |
| 역할 전환 안정화 | TX 이탈 시 RX 승격 및 복귀 제어 로직 정비 |
| 수집/전달 파이프라인 | UDP CSI 수집 → 전처리 → MQTT 업링크 경로 정리 |
| Baseline 수집 | Baseline 모드에서 세션 단위 원시 CSI 기록 및 업로드 지원 |

## 4. 담당자

| 이름 | 담당 |
|---|---|
| 박수민 | Embedded 메인, Edge Gateway |
| 장유진 | Embedded, OCR Fusion 일부 연계 |
| 이준영 | AI/Embedded 연계 |
| 이경민 | AI/Embedded 초기 테스트 |

## 5. 빠른 시작

1. 온보딩 문서 확인: [docs/setup-notes.md](docs/setup-notes.md)
2. Gateway 실행: [edge-gateway/README.md](edge-gateway/README.md)
3. Occupancy 노드 빌드/플래시: [occupancy-node/README.md](occupancy-node/README.md)
4. Fire 노드 빌드/플래시: [fire-detection-node/README.md](fire-detection-node/README.md)

## 6. 관련 명세

- Device-Device: `docs/protocols/device-device-spec.md`
- Device-Server: `docs/protocols/device-server-spec.md`
- ESP 플래시 가이드: `docs/guides/esp-flash-test-guide.md`
