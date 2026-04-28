# edge-gateway 작업 메모

이 문서는 `embedded/edge-gateway`의 현재 상태를 빠르게 파악하기 위한 개인용 정리본이다.  
기존 [README.md](README.md)는 개요 중심이고, 이 문서는 실제 코드 기준으로 무엇이 동작하는지 적어둔다.

## 1. 현재 구조 한 줄 요약

RPi가 **SWITCH_ROLE JSON**으로 ESP32 노드의 TX/RX 역할을 시분할 제어하고,  
RX 노드가 보내는 **CSI JSON** (raw_csi 포함)을 수집하여 **MQTT로 EC2 서버에 업링크**한다.  
EC2로부터 `home_id`, baseline, layout, 모드 명령을 수신하여 동작 상태를 관리한다.

## 2. 디렉터리 구조

```text
embedded/edge-gateway/
├─ README.md
├─ README_for_yujin.md          ← 이 파일
├─ requirements.txt             ← paho-mqtt, websockets
└─ src/
   ├─ config.py                 ← 포트, MQTT 주소, 토픽 헬퍼 함수
   ├─ node_registry.py          ← 노드(IP/MAC/node_id/role) 스레드 안전 저장소
   ├─ node_discovery.py         ← ESP32 HELLO JSON 수신 → 노드 등록
   ├─ role_controller.py        ← SWITCH_ROLE JSON broadcast (포트 5002)
   ├─ csi_collector.py          ← RX 노드 CSI JSON 수신 (포트 5001)
   ├─ home_id_manager.py        ← MQTT home-assignment retained 수신 → home_id 관리
   ├─ mode_manager.py           ← IDLE/FIRE/RESCUE/BASELINE_LEARNING 상태머신
   ├─ mqtt_client.py            ← 전체 MQTT pub/sub (hereo/ 토픽 체계)
   ├─ baseline_ws_client.py     ← WebSocket baseline 업로드 세션
   └─ main.py                   ← 전체 오케스트레이션
```

## 3. 실행 방법

```bash
pip install -r requirements.txt
python -m src.main
```

환경변수로 설정 오버라이드:

```bash
RPI_SERIAL=RPI-MYSERIAL MQTT_BROKER=192.168.1.10 SERVER_WS_URL=ws://ec2-addr:8080 python -m src.main
```

## 4. 포트·채널 설정 (`config.py`)

| 변수 | 기본값 | 방향 | 용도 |
|---|---|---|---|
| `CSI_PORT` | **5001** | RX ESP → RPi | CSI JSON 수신 |
| `CONTROL_PORT` | **5002** | RPi → ESP (broadcast) | SWITCH_ROLE JSON 송신 |
| `DISCOVERY_PORT` | 9000 | ESP → RPi (broadcast) | HELLO JSON 수신 |
| `MQTT_BROKER` | localhost | RPi ↔ EC2 | Mosquitto 브로커 |
| `RPI_SERIAL` | `RPI-DEFAULT-SERIAL` | - | home-assignment 토픽 구독용 |
| `SERVER_WS_URL` | `ws://localhost:8080` | RPi → EC2 | Baseline WS 업로드 |
| `TX_ROTATION_INTERVAL_S` | 0 | - | 자동 TX 로테이션 주기 (0=비활성) |

MQTT 토픽은 `config.py`의 헬퍼 함수로 생성한다:

```python
topic_healthcheck(home_id)        # hereo/{home_id}/status/healthcheck
topic_occupancy(home_id)          # hereo/{home_id}/event/occupancy
topic_control_system(home_id)     # hereo/{home_id}/control/system
topic_control_baseline(home_id)   # hereo/{home_id}/control/baseline
topic_control_layout(home_id)     # hereo/{home_id}/control/layout
topic_home_assignment(serial)     # hereo/device/{serial}/home-assignment
```

## 5. 각 모듈 설명

### 5.1 `node_registry.py`

ESP32 노드 상태를 `mac → Node`, `node_id → Node` 두 인덱스로 관리한다.

```python
Node: ip, mac, node_id(int), role(TX/RX), last_seen
```

주요 메서드:
- `register(ip, mac, node_id, role)`: 노드 등록/갱신
- `get_tx()`: 현재 TX 노드
- `get_rx_nodes()`: RX 노드 목록
- `alive_node_ids(stale_threshold_s=60)`: 최근 N초 내 응답한 node_id 목록

### 5.2 `node_discovery.py`

ESP32가 부팅 및 10초 주기로 보내는 HELLO JSON을 수신해서 노드를 등록한다.

수신 형식:
```json
{"role": "TX", "mac": "AA:BB:CC:DD:EE:FF", "node_id": 1}
```

`recvfrom`의 `src_ip`가 해당 노드의 도달 가능 IP로 등록된다.  
TX는 항상 `192.168.4.1` (AP 고정 IP)이고, RX는 DHCP로 할당된 IP다.

### 5.3 `role_controller.py`

SWITCH_ROLE JSON을 서브넷 broadcast로 전송한다.

```python
ctrl.switch_role(tx_node_id=1, rx_node_ids=[2,3,4], packet_count=100, interval_ms=10, guard_time_ms=3)
ctrl.rotate_tx()    # RX 노드 중 하나를 TX로 승격
ctrl.stop_all()     # STOP broadcast
```

전송 형식:
```json
{
  "cmd": "SWITCH_ROLE",
  "current_tx": 1,
  "current_rx": [2, 3, 4],
  "packet_count": 100,
  "interval_ms": 10,
  "guard_time_ms": 3,
  "server_time_ms": 1713781200000
}
```

**TX 교체 시 동작 순서:**
1. 새 TX에 `SWITCH_ROLE` → 재부팅 → AP "CSI_TEST_AP" 생성
2. 이전 TX에 `SWITCH_ROLE` (새 TX가 current_tx) → 재부팅 → 새 AP에 자동 접속
3. 나머지 RX들은 이전 AP 소멸 시 자동으로 새 AP에 재접속 (동일 SSID)

### 5.4 `csi_collector.py`

RX 노드에서 포트 5001 UDP로 오는 CSI JSON을 수신한다.

수신 형식:
```json
{
  "rx_node_id": 2,
  "tx_node_id": 1,
  "rssi": -42,
  "timestamp": 1713781200000,
  "raw_csi": [12, -4, 15, 8, ...]
}
```

파싱 결과는 `CsiFrame(rx_node_id, tx_node_id, raw_csi, rssi, timestamp)` 로 콜백에 전달된다.

### 5.5 `home_id_manager.py`

RPi 시리얼로 구독한 MQTT retained 메시지에서 `home_id`를 획득한다.

```
hereo/device/{RPI_SERIAL}/home-assignment  (retained)
→ {"home_id": "HOME-A304-1201", ...}
```

`home_id`가 없으면 MQTT 발행이 불가하므로, 부팅 후 이 값이 들어올 때까지 대기한다.  
재부팅 시 retained 메시지가 즉시 재전달되므로 별도 API 호출 불필요.

### 5.6 `mode_manager.py`

EC2 `control/system` 명령에 따라 게이트웨이 동작 모드를 관리한다.

```
IDLE  ──────────────────────────────────▶ IDLE
       ← START_SCAN + FIRE              
IDLE  ──────────────────────────────────▶ FIRE
       ← START_SCAN + RESCUE            
IDLE  ──────────────────────────────────▶ RESCUE
       ← START_SCAN + BASELINE_LEARNING 
IDLE  ──────────────────────────────────▶ BASELINE_LEARNING
       ← (session_closed 수신 시 자동)  
BASELINE_LEARNING ──────────────────────▶ IDLE
       ← STOP_SCAN + IDLE              
FIRE/RESCUE ─────────────────────────────▶ IDLE
```

`is_scanning()` → FIRE 또는 RESCUE 상태일 때 `True` (occupancy 스트림 활성 여부 판단).

### 5.7 `mqtt_client.py`

HERE:O MQTT 프로토콜 전체를 담당한다.

**구독:**
- `hereo/device/{serial}/home-assignment` (retained) → home_id 획득
- `hereo/{home_id}/control/system` → mode_manager 전달
- `hereo/{home_id}/control/baseline` (retained) → baseline 로컬 저장
- `hereo/{home_id}/control/layout` (retained) → layout 로컬 저장

**발행:**
- `hereo/{home_id}/status/healthcheck` (QoS 1, 30초 주기)
- `hereo/{home_id}/event/occupancy` (QoS 0, 500ms 주기, FIRE/RESCUE 모드만)

occupancy payload 형식:
```json
{
  "home_id": "HOME-A304-1201",
  "person_count": 2,
  "status": "STABLE",
  "location_zone": [{"x": 4.6, "y": 2.3}],
  "alive_node": [1, 3, 4],
  "tmp": 20.3,
  "timestamp": "2026-04-22T15:30:00.123Z"
}
```

### 5.8 `baseline_ws_client.py`

BASELINE_LEARNING 모드에서 EC2 서버에 raw CSI를 WebSocket으로 스트리밍한다.

엔드포인트: `{SERVER_WS_URL}/ws/baseline/{home_id}`

흐름:
```
session_start → (csi_frame × ~12000, 20Hz × 10분) → session_end
← session_ack ← progress(선택) ← session_closed
```

- `CsiCollector`의 콜백으로 `feed_frame()` 을 연결하면 실시간으로 프레임이 들어온다.
- `session_closed` 수신 후 WS 종료 → RPi는 자동 IDLE 복귀.
- 이후 GPU 계산이 끝나면 `control/baseline` MQTT retained로 결과가 온다.

## 6. 전체 데이터 흐름

```text
[부팅]
  RPi → MQTT 연결 → home-assignment 구독
  EC2 → retained home-assignment → home_id 획득
  RPi → control/system, baseline, layout 구독

[이벤트 발생]
  EC2 → control/system {START_SCAN, FIRE}
  RPi: mode = FIRE

[CSI 수집 주기]
  RPi → UDP broadcast SWITCH_ROLE → ESP32 (포트 5002)
  ESP32-TX: guard 후 N개 PING burst
  ESP32-RX: CSI → JSON UDP → RPi (포트 5001)
  RPi: CsiCollector → infer_occupancy() → mqtt_client.publish_occupancy()
  RPi → MQTT hereo/{home_id}/event/occupancy (500ms)

[Baseline 수집]
  EC2 → control/system {START_SCAN, BASELINE_LEARNING}
  RPi: mode = BASELINE_LEARNING → BaselineWsClient.run_session()
  RPi → WS session_start → csi_frame × N → session_end
  EC2 → GPU 계산 → MQTT control/baseline (retained)
  RPi: mode = IDLE (자동)

[healthcheck]
  RPi → MQTT hereo/{home_id}/status/healthcheck (30s)
```

## 7. 수정 포인트 가이드

### 포트·주소 변경
`src/config.py`

### RPi 시리얼 변경
환경변수: `RPI_SERIAL=RPI-MY-SERIAL python -m src.main`

### TX 로테이션 주기 설정
환경변수: `TX_ROTATION_INTERVAL_S=60 python -m src.main`

### SWITCH_ROLE 파라미터 조정 (패킷 수, 간격 등)
`src/config.py` → `TDM_PACKET_COUNT`, `TDM_INTERVAL_MS`, `TDM_GUARD_TIME_MS`

### Occupancy 추론 AI 모델 연결
`src/main.py` → `infer_occupancy()` 함수에 실제 모델 호출 추가:

```python
def infer_occupancy(frames, layout):
    result = my_model.predict(frames)
    return {
        "person_count": result.count,
        "status": result.status,
        "location_zone": result.zones,
        "tmp": read_temperature(),
    }
```

### ESP32 노드 추가
`node_config.c`에서 각 기기마다 고유한 `node_id` (1, 2, 3, ...) 설정 후 플래시.  
RPi는 HELLO 수신 시 자동으로 `node_registry`에 등록한다.

## 8. ESP32 node/ 펌웨어와의 관계

| ESP32 측 | Gateway 측 |
|---|---|
| `role_control.c` — 포트 5002 수신 | `role_controller.py` — 포트 5002 broadcast |
| `role_control.c` — HELLO 포트 9000 | `node_discovery.py` — 포트 9000 수신 |
| `data_uplink.c` — CSI JSON 포트 5001 | `csi_collector.py` — 포트 5001 수신 |
| `node_config.c` — `node_id` 설정 | `node_registry.py` — `node_id`로 인덱싱 |
