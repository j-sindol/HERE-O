# HERE:O 통신 아키텍처 명세

관련 문서:
- [Device-Device 통신 명세](../protocols/device-device-spec.md)
- [Device-Server 통신 명세](../protocols/device-server-spec.md)
- [HW 다이어그램](../../embedded/docs/hw-diagram.md)

---

## 1. 전체 토폴로지

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│  세대 내부 (Home)                                                                │
│                                                                                 │
│   ESP32-S3 [TX]                    ESP32-S3 [RX] × N                           │
│   ┌────────────┐  802.11 WiFi CSI  ┌────────────┐                              │
│   │ occupancy  │ ─────────────────▶│ occupancy  │                              │
│   │ node (TX)  │                   │ node (RX)  │                              │
│   └────────────┘                   └─────┬──────┘                              │
│                                          │ UDP :5001  (CSI uplink)             │
│   ESP32-C3 [Fire]                        │                                     │
│   ┌────────────┐                         │                                     │
│   │ fire-node  │                         │                                     │
│   │ DS18B20    │                         │                                     │
│   │ MQ-2       │                         │                                     │
│   └─────┬──────┘                         │                                     │
│         │ MQTT (직접 EC2)                │                                     │
│         │                               │                                     │
│  ┌──────▼───────────────────────────────▼──────────────────────────────────┐   │
│  │  Raspberry Pi (Edge Gateway)                                            │   │
│  │  ┌───────────────────────┐   ┌─────────────────────────────────────┐   │   │
│  │  │ wlan0 — ESP 전용 AP   │   │ edge-gateway (Python)               │   │   │
│  │  │ SSID: CSI_TEST_AP     │   │  · UDP 수신 :9000 / :5001           │   │   │
│  │  │ (DHCP for ESP nodes)  │   │  · UDP 송신 :5002 (role control)    │   │   │
│  │  └───────────────────────┘   │  · MQTT pub/sub                     │   │   │
│  │                              │  · WebSocket client (baseline only) │   │   │
│  │                              └─────────────────────────────────────┘   │   │
│  └─────────────────────────────────┬───────────────────────────────────────┘   │
│                                    │                                            │
│  ┌─────────────────────┐           │                                            │
│  │  AP (집 공유기)      │◄──────────┘ ethernet / wlan1 (인터넷)                  │
│  └─────────────────────┘                                                        │
└───────────────────────────────────────────────────────────┬─────────────────────┘
                                                            │ internet
                                                            │
                             ┌──────────────────────────────▼──────────────────────┐
                             │  EC2 (AWS)                                           │
                             │  ┌────────────┐  ┌───────────────┐  ┌────────────┐  │
                             │  │ Mosquitto  │  │  Spring Boot  │  │ RabbitMQ   │  │
                             │  │ MQTT       │  │  WebSocket    │  │ MQ Broker  │  │
                             │  │ Broker     │  │  Server       │  │            │  │
                             │  └────────────┘  └───────────────┘  └─────┬──────┘  │
                             └─────────────────────────────────────────── ┼ ────────┘
                                                                          │ AMQP / STOMP-WSS
                                                                 ┌────────▼────────┐
                                                                 │  GPU Server      │
                                                                 │  · Baseline SVD  │
                                                                 │  · Floor OCR     │
                                                                 └─────────────────┘
```

---

## 2. 컴포넌트 역할 요약

| 컴포넌트 | 칩 | 역할 | 통신 인터페이스 |
|---|---|---|---|
| occupancy-node TX | ESP32-S3 | 802.11 WiFi 패킷 주기 송출 (CSI 기준 신호) | WiFi 802.11 |
| occupancy-node RX | ESP32-S3 | TX 신호 수신 → CSI 추출 → RPi UDP 전송 | WiFi rx / UDP tx |
| fire-detection-node | ESP32-C3 | 온도(DS18B20) + 가스(MQ-2) 측정, 임계값 초과 시 EC2에 MQTT 발신 | WiFi / MQTT |
| RPi wlan0 (AP) | RPi 4/5 | ESP 전용 고정 AP (SSID: CSI_TEST_AP) | WiFi AP |
| RPi edge-gateway | RPi 4/5 | UDP 수집 → CSI 처리 → MQTT/WS 업링크 | UDP / MQTT / WS |
| 집 공유기 (AP) | — | RPi에 인터넷 연결 제공 | Ethernet / WiFi |
| EC2 | AWS | MQTT 브로커(Mosquitto), WS 서버(Spring Boot), MQ 브로커(RabbitMQ) | MQTT / WSS / AMQP |
| GPU Server | — | Baseline SVD 계산, 도면 OCR | RabbitMQ (STOMP-WSS) |

---

## 3. 계층별 통신 프로토콜

### 3.1 ESP TX → ESP RX : WiFi 802.11 (CSI)

```
ESP32-S3 [TX]  ─────── 802.11 WiFi ───────▶  ESP32-S3 [RX]
               (burst: 100 pkt / cycle,
                interval 10 ms)
```

- TX는 RPi wlan0 AP에 연결된 상태에서 주기적으로 WiFi 패킷 송출
- RX는 동일 AP에 연결하여 TX 신호를 수신하고 CSI(Channel State Information) 추출
- **CSI grouping key**: `tx_mac + sequence`
- **burst timing**: `guard_time_ms + (packet_count × interval_ms) + cooldown_ms`

### 3.2 ESP ↔ RPi : UDP broadcast

모든 메시지는 UTF-8 JSON, RPi의 wlan0 AP 네트워크 내 브로드캐스트.

#### 포트 구성

| Port | 방향 | 용도 |
|---|---|---|
| `9000` | ESP → RPi (Up) / RPi → ESP (Down) | Provisioning, HELLO, BUTTON_EVENT, READY_FOR_TX |
| `5001` | ESP RX → RPi (Up) | CSI uplink |
| `5002` | RPi → ESP (Down) | Role 제어 (SET_ROLE / SWITCH_ROLE / STOP / SET_DEBUG_LOGGING) |

#### Up 메시지 (ESP → RPi, :9000)

| 메시지 타입 | 핵심 필드 | 설명 |
|---|---|---|
| `PROVISION_AND_PAIR_REQUEST` | `mac` | 미프로비저닝 ESP의 첫 온보딩 요청 |
| `HELLO` | `role` (TX/RX), `mac` | 부팅·역할 변경 후 상태 광고 |
| `BUTTON_EVENT` | `mac`, `action: PAIR_OR_SELECT_TX` | 사용자 BOOT 버튼 입력 의도 전달 |
| `READY_FOR_TX` | `mac`, `tx_mac`, `esp_num` | RX가 AP 연결 + CSI enable 완료 알림 |

#### Down 메시지 (RPi → ESP, :9000 / :5002)

| 메시지 타입 | Port | 핵심 필드 | 설명 |
|---|---|---|---|
| `PROVISION_AND_PAIR_RESPONSE` | 9000 | `ssid`, `password`, `bssid`, `device_serial`, `esp_num` | AP 접속 정보 + 논리 번호 할당 |
| `SET_ROLE` | 5002 | `target_mac`, `role`, `persist` | 특정 ESP 역할 고정 |
| `SWITCH_ROLE` | 5002 | `current_tx_mac`, `current_rx_macs`, `packet_count`, `server_time_ms` | CSI cycle 시작 — TX/RX 일괄 전환 |
| `STOP` | 5002 | *(없음)* | 현재 burst 중단 |
| `SET_DEBUG_LOGGING` | 5002 | `enabled`, `device_serial` | ESP debug 로그 on/off |

#### CSI Uplink (ESP RX → RPi, :5001)

```json
{
  "rx_mac": "1c:db:d4:9d:91:5c",
  "tx_mac": "1c:db:d4:9d:90:58",
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff",
  "sequence": 184,
  "rssi": -42,
  "timestamp": "2026-04-29T07:00:00.000Z",
  "raw_csi": [12, -4, 15, 8, "..."]
}
```

RPi는 `tx_mac + sequence` 기준으로 frame set 그룹핑, `esp_num`으로 역매핑.

---

### 3.3 RPi ↔ EC2 : MQTT (Mosquitto)

```
RPi (Publisher/Subscriber)  ◄──── Mosquitto Broker (EC2) ────▶  Fire Sensor
```

#### 토픽 매트릭스

| 토픽 | 방향 | QoS | Retained | 활성 모드 |
|---|---|---|---|---|
| `hereo/{home_id}/status/healthcheck` | RPi → EC2 | 1 | No | **항상** (30초 주기) |
| `hereo/{home_id}/event/occupancy` | RPi → EC2 | 0 | No | **FIRE / RESCUE** (500ms) |
| `hereo/{home_id}/event/firealarm` | 화재경보기 → EC2 | 1 | No | 감지 즉시 1회 |
| `hereo/{home_id}/control/system` | EC2 → RPi | 1 | No | 모드 전환 시 |
| `hereo/{home_id}/control/baseline` | EC2 → RPi | 1 | **Yes** | GPU 계산 완료 후 |
| `hereo/{home_id}/control/layout` | EC2 → RPi | 1 | **Yes** | ESP 등록 완료 시 |
| `hereo/{home_id}/control/esp/on` | EC2 → RPi | 1 | No | 관리자 전원 명령 |
| `hereo/device/{serial}/home-assignment` | EC2 → 디바이스 | 1 | **Yes** | 디바이스 등록 시 |

#### control/system 유효 명령 조합

| command | mode | RPi 동작 |
|---|---|---|
| `START_SCAN` | `FIRE` | occupancy 스트림 시작 (500ms, QoS 0) |
| `START_SCAN` | `RESCUE` | occupancy 스트림 시작 (500ms, QoS 0) |
| `START_SCAN` | `BASELINE_LEARNING` | WebSocket 세션 개시 → CSI 업로드 |
| `STOP_SCAN` | `IDLE` | 모든 탐지 중단, healthcheck만 유지 |

---

### 3.4 RPi → EC2 : WebSocket (BASELINE_LEARNING 전용)

```
wss://{server}/ws/baseline/{home_id}
Subprotocol: hereo.baseline.v1
```

MQTT `control/system {mode: BASELINE_LEARNING}` 수신 → RPi가 WS 연결 개시.

#### 메시지 흐름

```
RPi                                  EC2
 │── session_start ─────────────────▶│  (n_nodes, n_subcarriers, expected_frames)
 │◀─ session_ack ─────────────────── │  (session_id 발급)
 │                                   │
 │── csi_frame × ~12,000 ───────────▶│  (20 Hz × 10분, S3 Multipart 비동기 업로드)
 │◀─ progress (선택, 주기적) ─────── │
 │                                   │
 │── session_end ──────────────────▶ │
 │◀─ session_closed ──────────────── │
 │── WS CLOSE ────────────────────▶  │
 │   (RPi: IDLE 자동 복귀)           │
                                      │ RabbitMQ enqueue → GPU
                                      │ (수 초 ~ 수 분)
 │◀─ MQTT control/baseline (retained) │  (GPU 계산 완료 후)
```

- WS는 업로드 전용. **baseline 결과는 WS가 아닌 MQTT `control/baseline` (retained)로 수신**
- `session_closed` 수신 즉시 RPi는 자동으로 IDLE 복귀 (별도 STOP_SCAN 불필요)
- 재연결 정책: 지수 백오프 (1s → 2s → ... max 30s), v1은 재연결 = 새 세션

---

### 3.5 EC2 ↔ GPU : RabbitMQ

```
EC2 ──▶ hereo.baseline.compute ──▶ GPU  (S3 pre-signed URL 포함)
EC2 ◀── hereo.baseline.result  ◀── GPU  (baseline 값 전체)

EC2 ──▶ hereo.ocr.request      ──▶ GPU  (도면 이미지 S3 URL)
EC2 ◀── hereo.ocr.result       ◀── GPU  (polygon JSON 직접 전달)
```

- GPU는 AMQP(5672) 대신 **STOMP over WSS** (`wss://{ec2}/rabbitmq-ws/`) 사용
- GPU → S3: pre-signed URL로 raw CSI JSONL 다운로드 (1시간 유효)
- EC2는 baseline 결과 수신 후 MQTT `control/baseline` (retain=true) 발행

---

## 4. 운영 모드별 통신 흐름

### 4.1 IDLE (기본 상태)

```
RPi ──── MQTT QoS 1, 30s ────▶ EC2
         hereo/{home_id}/status/healthcheck
         { home_id, timestamp }
```

- 화재경보기 독립 대기: `hereo/device/{serial}/home-assignment` 구독 → home_id 보유

---

### 4.2 FIRE 모드

```
[화재경보기 trigger]
   화재경보기 ── MQTT QoS 1, 1회 ──▶ EC2
                hereo/{home_id}/event/firealarm

EC2 (신규 incident 생성, origin_home_id 확정)
   EC2 ── MQTT QoS 1 ──▶ 건물 전 RPi fanout
          hereo/{home_X}/control/system
          { command: START_SCAN, mode: FIRE }

각 RPi
   1. ESP SWITCH_ROLE 명령 UDP :5002 브로드캐스트
   2. ESP TX → RX 버스트 → RX가 UDP :5001 CSI uplink
   3. RPi CSI 처리 → occupancy 추론
   RPi ── MQTT QoS 0, 500ms ──▶ EC2
          hereo/{home_id}/event/occupancy
          { person_count, status, location_zone, alive_node }

EC2 ── WebSocket ──▶ FE
       /topic/buildings/{id}/live  (500ms)
       /topic/fire-buildings       (스냅샷)
```

- **화재 번짐 시**: 타 세대 firealarm은 무시 (origin_home_id 고정)
- occupancy `status`: `STABLE` / `WEAK` / `NONE` / `UNKNOWN`

---

### 4.3 RESCUE 모드

```
[FE 관리자 수동 트리거]
   FE ── REST ──▶ EC2: POST /homes/{home_id}/rescue/start

EC2 (신규 incident 생성, 대상 세대만)
   EC2 ── MQTT QoS 1 ──▶ 대상 RPi 1개
          hereo/{home_id}/control/system
          { command: START_SCAN, mode: RESCUE }

대상 RPi
   RPi ── MQTT QoS 0, 500ms ──▶ EC2
          hereo/{home_id}/event/occupancy
```

- FIRE와 동일한 occupancy 스트림, 단 **대상 세대 1개만** 스캔
- 종료: `POST /incidents/{id}/close` → `STOP_SCAN IDLE` → RPi IDLE 복귀

---

### 4.4 BASELINE_LEARNING 모드

```
[FE 관리자 트리거]
   FE ── REST ──▶ EC2: POST /baseline/trigger

EC2 ── MQTT QoS 1 ──▶ RPi
       hereo/{home_id}/control/system
       { command: START_SCAN, mode: BASELINE_LEARNING }

RPi
   1. WSS 연결 개시: wss://{server}/ws/baseline/{home_id}
   2. session_start 송신 (n_nodes, n_subcarriers, expected_frames)
   3. 서버로부터 session_ack (session_id 수령)
   4. ESP SWITCH_ROLE (UDP :5002) → CSI 수집 시작
   5. csi_frame × ~12,000건 WS 송신 (20 Hz × 10분)
   6. session_end 송신 → session_closed 수신
   7. WS 종료 → RPi 자동 IDLE 복귀

EC2
   → S3 Multipart Upload (5MB 단위)
   → RabbitMQ hereo.baseline.compute (s3_raw_csi_url 포함)

GPU
   → S3에서 raw_csi.jsonl 다운로드
   → SVD 계산 (수 초 ~ 수 분)
   → RabbitMQ hereo.baseline.result 발행

EC2
   → MQTT PUBLISH hereo/{home_id}/control/baseline (QoS 1, retain=true)

RPi
   → baseline 로컬 저장 → FIRE/RESCUE 추론에 사용
```

---

## 5. 메시지/포트/토픽 전체 요약

### UDP (ESP ↔ RPi 내부망)

| Port | 방향 | 메시지 | 비고 |
|---|---|---|---|
| 9000 | ESP → RPi | `PROVISION_AND_PAIR_REQUEST`, `HELLO`, `BUTTON_EVENT`, `READY_FOR_TX` | 온보딩 + 상태 광고 |
| 9000 | RPi → ESP | `PROVISION_AND_PAIR_RESPONSE` | AP 접속 정보 배포 |
| 5001 | ESP RX → RPi | CSI uplink (raw_csi JSON) | 고빈도 데이터 |
| 5002 | RPi → ESP | `SET_ROLE`, `SWITCH_ROLE`, `STOP`, `SET_DEBUG_LOGGING` | 역할 제어 |

### MQTT 토픽 (RPi / 화재경보기 ↔ EC2)

| 토픽 | 발신자 | QoS | Retained | 주기/조건 |
|---|---|---|---|---|
| `hereo/{home_id}/status/healthcheck` | RPi | 1 | No | 30초 |
| `hereo/{home_id}/event/occupancy` | RPi | 0 | No | 500ms (FIRE/RESCUE만) |
| `hereo/{home_id}/event/firealarm` | 화재경보기 | 1 | No | 감지 즉시 1회 |
| `hereo/{home_id}/control/system` | EC2 | 1 | No | 모드 변경 시 |
| `hereo/{home_id}/control/baseline` | EC2 | 1 | **Yes** | GPU 계산 완료 후 |
| `hereo/{home_id}/control/layout` | EC2 | 1 | **Yes** | ESP 등록 완료 1회 |
| `hereo/{home_id}/control/esp/on` | EC2 | 1 | No | 관리자 명령 시 |
| `hereo/device/{serial}/home-assignment` | EC2 | 1 | **Yes** | 디바이스 등록 1회 |

### WebSocket (RPi → EC2, BASELINE_LEARNING 전용)

| 엔드포인트 | 방향 | 메시지 | 조건 |
|---|---|---|---|
| `wss://{server}/ws/baseline/{home_id}` | RPi → EC2 | `session_start`, `csi_frame`, `session_end` | BASELINE_LEARNING 중 |
| `wss://{server}/ws/baseline/{home_id}` | EC2 → RPi | `session_ack`, `progress`, `session_closed`, `error` | 동일 세션 내 |

### RabbitMQ (EC2 ↔ GPU)

| 큐 | Publisher | Consumer | 내용 |
|---|---|---|---|
| `hereo.baseline.compute` | EC2 | GPU | S3 raw_csi_url + 메타 |
| `hereo.baseline.result` | GPU | EC2 | baseline 값 전체 or 실패 코드 |
| `hereo.ocr.request` | EC2 | GPU | 도면 이미지 S3 URL |
| `hereo.ocr.result` | GPU | EC2 | polygon JSON |

---

## 6. RPi 모드 전이 다이어그램

```
               ┌──────────────────┐
  (부팅 완료)  │                  │  control/system
 ────────────▶ │      IDLE        │◀──── { STOP_SCAN, IDLE }
               │  healthcheck 30s │
               └──────────────────┘
                        │
             control/system 수신
          ┌─────────────┼─────────────┐
          │             │             │
  {FIRE}  │     {RESCUE}│  {BASELINE  │
          ▼             ▼   LEARNING} ▼
   ┌──────────┐  ┌──────────┐  ┌──────────────────┐
   │  FIRE    │  │  RESCUE  │  │ BASELINE_LEARNING │
   │          │  │          │  │                  │
   │occupancy │  │occupancy │  │ WS CSI upload    │
   │500ms QoS0│  │500ms QoS0│  │ ~10분 20Hz       │
   └────┬─────┘  └────┬─────┘  └────────┬─────────┘
        │             │                  │ session_closed
        │             │                  ▼ (자동)
        │       STOP_SCAN IDLE      IDLE 복귀
        └─────────────┘
```

---

## 7. 디바이스 식별자 체계

| 구분 | 형식 | 예시 | 용도 |
|---|---|---|---|
| ESP on-wire MAC | `aa:bb:cc:dd:ee:ff` | `1c:db:d4:9d:91:5c` | D2D payload `mac` 필드 |
| ESP 논리 번호 | `esp_num` (int) | `2` | occupancy `alive_node`, WS `esp_num` |
| ESP 저장용 식별자 | `ESP-MAC-{mac}` | `ESP-MAC-1c:db:d4:9d:91:5c` | RPi 내부 저장 |
| RPi 식별자 | `RPI-MAC-{mac}` | `RPI-MAC-aa:bb:cc:dd:ee:ff` | `device_serial` 필드 |
| 화재경보기 시리얼 | `FS-{id}` | `FS-7F12-9933` | firealarm `serial_number` |
| 세대 ID | `HOME-{buildingId}-{floor}{seq}` | `HOME-101-1201` | MQTT 토픽 경로 |

---

## 8. 온보딩 & 페어링 흐름

```
[신규 ESP 온보딩]

ESP (unprovisioned)
  │── UDP :9000 PROVISION_AND_PAIR_REQUEST { mac } ──▶ RPi
  │◀─ UDP :9000 PROVISION_AND_PAIR_RESPONSE          ──│
  │   { ssid, password, bssid, device_serial, esp_num }
  │
  │ (AP 연결 완료)
  │── UDP :9000 HELLO { role: RX, mac } ──▶ RPi
      RPi: esp_num ↔ mac 매핑 저장

[TX 선택 (이미 페어링된 ESP)]

사용자 → BOOT 버튼
ESP ── UDP :9000 BUTTON_EVENT { mac, action: PAIR_OR_SELECT_TX } ──▶ RPi
ESP ── UDP :9000 HELLO { role: TX, mac } ──────────────────────────▶ RPi
RPi: 해당 MAC을 initial TX로 확정 → baseline/scan cycle 시작 TX로 사용

[CSI cycle 시작]

RPi ── UDP :5002 SWITCH_ROLE { current_tx_mac, current_rx_macs,
                               packet_count, interval_ms, server_time_ms } ──▶ ESP All
TX ESP: burst 송출 시작
RX ESP: CSI 수집 → UDP :5001 csi_frame 전송
RPi: tx_mac + sequence 기준 그룹핑 → 추론
```

---

*통신 계약 변경 시 [device-device-spec.md](../protocols/device-device-spec.md) 및 [device-server-spec.md](../protocols/device-server-spec.md)도 함께 갱신.*
