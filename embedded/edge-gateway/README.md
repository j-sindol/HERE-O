# Edge Gateway

Raspberry Pi 기반 임베디드 게이트웨이 문서.
ESP 노드 탐지/페어링, CSI 수집, 백엔드 업링크 담당.

## 1. 역할

- ESP 노드 Discovery 및 등록
- `esp_num <-> mac` 페어링 상태 유지
- CSI UDP 수집 및 전처리 파이프라인 연결
- 백엔드 MQTT/STOMP 업링크
- Baseline 수집/저장/업로드

## 2. 주요 구조

```text
edge-gateway/
├── src/
│   ├── main.py
│   ├── core/       # 설정, 상태, 저장소
│   ├── nodes/      # discovery, tracker, pairing, role 제어
│   ├── pipeline/   # CSI 수집/전처리/추론 연계
│   ├── uplink/     # MQTT, WS 업로드
│   └── app/        # collection UI
├── scripts/        # 실행/운영 보조 스크립트
├── tests/          # 단위 테스트
└── .env.example
```

## 3. 실행 방법

```bash
cd embedded/edge-gateway
python3 -m venv .venv
source .venv/bin/activate   # Windows는 .venv\\Scripts\\activate
pip install -r requirements.txt
python src/main.py
```

## 4. 운영 포인트

- `wlan0`: ESP AP 통신 전용
- `eth0`: 서버/브로커 통신 전용
- 페어링은 1회 등록 후 유지, 역할 전환은 런타임 제어
- TX 이탈 시 대체 TX 선출 및 복구 시나리오 반영

## 5. 주요 스크립트

| 스크립트 | 목적 |
|---|---|
| `scripts/start_ap.sh` | AP/NIC 준비 |
| `scripts/run_gateway.sh` | 게이트웨이 실행 |
| `scripts/test_mqtt_publish.py` | MQTT 송신 점검 |
| `scripts/auto_baseline_loop.py` | Baseline 반복 수집 |

## 6. Payload 예시

### 6.1 Occupancy 업링크 예시

Topic 예시: `home/{homeId}/occupancy`

```json
{
  "homeId": 101,
  "txMac": "24:6f:28:aa:bb:cc",
  "rxMac": "24:6f:28:11:22:33",
  "timestamp": "2026-05-21T09:10:00+09:00",
  "personCount": 2,
  "locationZone": "living_room",
  "status": "NORMAL"
}
```

### 6.2 Fire 이벤트 예시

Topic 예시: `home/{homeId}/firealarm`

```json
{
  "homeId": 101,
  "nodeMac": "f4:12:fa:de:ad:be",
  "temperatureC": 73.4,
  "gasPpm": 640,
  "detectedAt": "2026-05-21T09:10:03+09:00",
  "level": "CRITICAL"
}
```

### 6.3 제어 명령 예시

Topic 예시: `control/{homeId}/system`

```json
{
  "command": "START_SCAN",
  "target": "ALL",
  "requestedAt": "2026-05-21T09:11:00+09:00"
}
```

세부 계약은 `docs/protocols/device-device-spec.md`, `docs/protocols/device-server-spec.md` 기준.

## 7. 담당자

| 이름 | 담당 |
|---|---|
| 박수민 | Edge Gateway 메인 구현/운영 |
| 이준영 | AI/Embedded 연동 |
| 이경민 | 초기 테스트/검증 |
