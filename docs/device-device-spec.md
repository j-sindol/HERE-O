# HERE:O Device-Device 통신 명세

관련 운영 문서:

- [ESP 플래시 및 테스트 가이드](./esp-flash-test-guide.md)
- [Docs Index](./README.md)

본 문서는 **ESP occupancy node ↔ RPi edge gateway** 사이의 최종 통신 명세를 정의한다.  
기준은 **occupancy v2 방향**이며, payload 필드명은 기존 구현에서 이미 사용 중인 형식을 최대한 유지한다.

---

## [0] 공통 규칙

### 0.1 기본 원칙

- **Payload 형식**: 모든 D2D 메시지는 UTF-8 JSON을 사용한다.
- **필드 네이밍**: JSON 필드는 `snake_case` 를 사용한다.
- **시간 표기**:
  - 사용자/기록용 timestamp: **ISO 8601 UTC**
  - 동기화용 timestamp: **Unix milliseconds**
- **역할 구조**:
  - RPi는 고정 AP 및 제어/수집 anchor 이다.
  - ESP의 `TX` / `RX` 는 **AP 역할이 아니라 sensing 역할**이다.

### 0.2 식별자 규칙

| 구분 | 형식 | 설명 |
|---|---|---|
| ESP 물리 식별자 | `aa:bb:cc:dd:ee:ff` | canonical ESP MAC |
| 논리 식별자 | `esp_num` | pairing 시 RPi가 할당 |
| RPi 소유 식별자 | `RPI-MAC-{lowercase mac}` | 예: `RPI-MAC-aa:bb:cc:dd:ee:ff` |
| ESP 저장용 식별자 | `ESP-MAC-{lowercase mac}` | 예: `ESP-MAC-1c:db:d4:9d:91:5c` |

추가 규칙:

- RPi는 `device_serial` 비교 시 대소문자를 구분하지 않는다.
- ESP 저장용 식별자도 lowercase normalize 기준으로 저장/비교한다.
- **단, on-wire D2D payload 의 `mac` 계열 필드는 항상 순수 MAC 문자열**을 사용한다.

적용 대상 예시:

- `mac`
- `target_mac`
- `current_tx_mac`
- `current_rx_macs`
- `rx_mac`
- `tx_mac`

### 0.3 포트 규칙

| 용도 | Transport | Port |
|---|---|---|
| provisioning / discovery / pairing 이벤트 | UDP broadcast | `9000` |
| CSI uplink | UDP broadcast | `5001` |
| role control | UDP broadcast | `5002` |

### 0.4 네트워크 규칙

- RPi `wlan0` 는 ESP 전용 **고정 AP** 이다.
- 모든 ESP는 onboarding 완료 후 저장된 **SSID + BSSID** 기준으로 해당 AP에만 연결한다.
- `device_serial` 은 **소유 게이트웨이 식별자** 이다.
- CSI source 판별은 AP BSSID 가 아니라 **`current_tx_mac` 기준**으로 수행한다.

---

# [1] UDP 통신 명세

## 1.1 Provisioning / Onboarding

신규 ESP는 provisioning 과 pairing 을 하나의 onboarding 단계로 수행한다.

### 1.1.1 [Up] `PROVISION_AND_PAIR_REQUEST`

- **Transport**: UDP broadcast
- **Port**: `9000`
- **송신 주체**: Unprovisioned ESP

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | O | 항상 `PROVISION_AND_PAIR_REQUEST` | `"PROVISION_AND_PAIR_REQUEST"` |
| `mac` | string | O | 요청 ESP의 canonical MAC | `"1c:db:d4:9d:91:5c"` |

### 예시

```json
{
  "type": "PROVISION_AND_PAIR_REQUEST",
  "mac": "1c:db:d4:9d:91:5c"
}
```

### 규칙

- unprovisioned ESP만 전송한다.
- 유효한 응답을 받을 때까지 재전송할 수 있다.
- RPi는 수신 시 다음 사용 가능한 `esp_num` 을 할당한다.

---

### 1.1.2 [Down] `PROVISION_AND_PAIR_RESPONSE`

- **Transport**: UDP broadcast
- **Port**: `9000`
- **송신 주체**: RPi

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | O | 항상 `PROVISION_AND_PAIR_RESPONSE` | `"PROVISION_AND_PAIR_RESPONSE"` |
| `mac` | string | O | 응답 대상 ESP MAC | `"1c:db:d4:9d:91:5c"` |
| `ssid` | string | O | RPi 고정 AP SSID | `"CSI_TEST_AP"` |
| `password` | string | O | RPi 고정 AP password | `"12345678"` |
| `bssid` | string | O | RPi AP BSSID | `"aa:bb:cc:dd:ee:ff"` |
| `device_serial` | string | O | 소유 게이트웨이 식별자 | `"RPI-MAC-aa:bb:cc:dd:ee:ff"` |
| `esp_num` | integer | O | 할당된 논리 노드 번호 | `3` |

### 예시

```json
{
  "type": "PROVISION_AND_PAIR_RESPONSE",
  "mac": "1c:db:d4:9d:91:5c",
  "ssid": "CSI_TEST_AP",
  "password": "12345678",
  "bssid": "aa:bb:cc:dd:ee:ff",
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff",
  "esp_num": 3
}
```

### 규칙

- ESP는 자신의 `mac` 와 일치하는 응답만 수용한다.
- ESP는 `ssid`, `password`, `bssid`, `device_serial`, `esp_num` 을 저장한다.
- onboarding 완료 후 ESP는 `HELLO(role=RX, mac)` 를 전송한다.

---

## 1.2 [Up] HELLO

ESP가 자신의 현재 sensing role 상태를 광고한다.

- **Transport**: UDP broadcast
- **Port**: `9000`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | O | 항상 `HELLO` | `"HELLO"` |
| `role` | string enum | O | `TX` 또는 `RX` | `"RX"` |
| `mac` | string | O | canonical ESP MAC | `"1c:db:d4:9d:91:5c"` |

### 예시

```json
{
  "type": "HELLO",
  "role": "RX",
  "mac": "1c:db:d4:9d:91:5c"
}
```

### 규칙

- `HELLO` 는 상태 광고용 메시지이다.
- `HELLO` 단독으로는 pairing 의 사용자 의도를 증명하지 않는다.
- onboarding 완료 후 RPi는 자신이 소유하지 않은 ESP의 `HELLO` 를 제어 대상으로 사용하지 않는다.

---

## 1.3 [Up] BUTTON_EVENT

사용자가 BOOT 버튼을 누르면 ESP가 pairing / TX 선택 의도를 전달한다.

- **Transport**: UDP broadcast
- **Port**: `9000`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | O | 항상 `BUTTON_EVENT` | `"BUTTON_EVENT"` |
| `mac` | string | O | canonical ESP MAC | `"1c:db:d4:9d:91:5c"` |
| `device_serial` | string | △ | onboarding 이후 포함 | `"RPI-MAC-aa:bb:cc:dd:ee:ff"` |
| `action` | string | O | 현재는 `PAIR_OR_SELECT_TX` | `"PAIR_OR_SELECT_TX"` |

### 예시

```json
{
  "type": "BUTTON_EVENT",
  "mac": "1c:db:d4:9d:91:5c",
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff",
  "action": "PAIR_OR_SELECT_TX"
}
```

### 규칙

- `BUTTON_EVENT` 는 사용자 의도를 전달한다.
- RPi는 반드시 아래 두 이벤트를 함께 확인해야 한다.
  - `BUTTON_EVENT(mac)`
  - 직후의 `HELLO(role=TX, mac)`
- onboarding 이전에는 `device_serial` 이 비어 있거나 생략될 수 있다.
- onboarding 이후에는 저장된 `device_serial` 을 포함해야 한다.
- `PAIRING_SIGNAL` 은 legacy 호환 대상일 뿐, 표준 pairing 이벤트는 `BUTTON_EVENT` 이다.

---

## 1.3.1 [Up] READY_FOR_TX

RX ESP가 AP connect 및 CSI enable 완료 후, 현재 TX 기준 handoff readiness를 RPi에 알리는 메시지입니다.

- **Transport**: UDP broadcast
- **Port**: `9000`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | O | 고정값 `READY_FOR_TX` | `"READY_FOR_TX"` |
| `mac` | string | O | canonical ESP MAC | `"1c:db:d4:9d:91:5c"` |
| `tx_mac` | string | O | 현재 cycle의 TX MAC | `"1c:db:d4:9d:90:58"` |
| `esp_num` | integer | X | onboarding 된 경우 포함되는 노드 번호 | `2` |
| `device_serial` | string | O | 게이트웨이 식별자 | `"RPI-MAC-aa:bb:cc:dd:ee:ff"` |

### 예시

```json
{
  "type": "READY_FOR_TX",
  "mac": "1c:db:d4:9d:91:5c",
  "tx_mac": "1c:db:d4:9d:90:58",
  "esp_num": 2,
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff"
}
```

### 규칙

- RX는 `SWITCH_ROLE` 적용 후 AP connect + CSI enable이 완료되면 `READY_FOR_TX`를 전송합니다.
- RPi는 `tx_mac`별 ready RX 집합을 구성해 handoff 완료 판정 보조 신호로 사용합니다.
- `device_serial`이 현재 게이트웨이와 일치하는 메시지만 처리합니다.

---

## 1.4 Pairing Flow

### 1.4.1 신규 보드 onboarding + pairing

1. ESP가 `UNPROVISIONED` 상태로 부팅
2. 사용자가 BOOT 버튼 입력
3. ESP가 `PROVISION_AND_PAIR_REQUEST(mac)` 전송
4. RPi가 `PROVISION_AND_PAIR_RESPONSE(...)` 응답
5. ESP가 provisioning 정보 저장
6. ESP가 `HELLO(role=RX, mac)` 전송
7. RPi가 `esp_num <-> mac` 매핑 저장

### 1.4.2 이미 onboarding 된 보드 pairing

1. 사용자가 새 ESP의 BOOT 버튼 입력
2. ESP가 `BUTTON_EVENT(mac)` 전송
3. ESP가 `HELLO(role=TX, mac)` 전송
4. RPi가 새 MAC 으로 판단하면 다음 `esp_num` 할당
5. RPi가 `SET_ROLE(target_mac, RX, persist=true)` 전송
6. ESP가 `RX` 로 복귀

### 1.4.3 Initial TX selection

1. 사용자가 이미 paired 된 ESP의 BOOT 버튼 입력
2. ESP가 `BUTTON_EVENT(mac)` 전송
3. ESP가 `HELLO(role=TX, mac)` 전송
4. RPi가 해당 MAC 을 initial TX 로 확정
5. 이후 baseline / scan cycle 에서 시작 TX 로 사용 가능

---

## 1.5 [Down] SET_ROLE

- **Transport**: UDP broadcast
- **Port**: `5002`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `cmd` | string | O | 항상 `SET_ROLE` | `"SET_ROLE"` |
| `target_mac` | string | O | 대상 ESP MAC | `"1c:db:d4:9d:91:5c"` |
| `role` | string enum | O | `TX` 또는 `RX` | `"RX"` |
| `persist` | boolean | O | 저장 여부 | `true` |

### 예시

```json
{
  "cmd": "SET_ROLE",
  "target_mac": "1c:db:d4:9d:91:5c",
  "role": "RX",
  "persist": true
}
```

### 규칙

- ESP는 `target_mac` 이 자신의 MAC 과 일치할 때만 적용한다.
- 일시적인 `RX -> TX` 승격은 `persist=false` 를 사용한다.
- initial TX selection 및 일반 운영 role 변경은 `persist=true` 를 사용한다.

---

## 1.6 [Down] SWITCH_ROLE

- **Transport**: UDP broadcast
- **Port**: `5002`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `cmd` | string | O | 항상 `SWITCH_ROLE` | `"SWITCH_ROLE"` |
| `current_tx_mac` | string | O | 현재 CSI cycle 의 TX MAC | `"1c:db:d4:9d:90:58"` |
| `current_rx_macs` | array<string> | O | 참여 RX MAC 목록 | `["1c:db:d4:9d:91:5c"]` |
| `packet_count` | integer | O | TX burst packet 수 | `100` |
| `interval_ms` | integer | O | burst 간격 | `10` |
| `guard_time_ms` | integer | O | burst 시작 전 guard time | `3` |
| `server_time_ms` | integer | O | RPi 기준 Unix ms | `1714360000000` |

### 예시

```json
{
  "cmd": "SWITCH_ROLE",
  "current_tx_mac": "1c:db:d4:9d:90:58",
  "current_rx_macs": [
    "1c:db:d4:9d:91:5c",
    "1c:db:d4:9d:92:60"
  ],
  "packet_count": 100,
  "interval_ms": 10,
  "guard_time_ms": 3,
  "server_time_ms": 1714360000000
}
```

### 규칙

- 자신의 MAC 이 `current_tx_mac` 이면 TX 역할을 수행한다.
- 자신의 MAC 이 `current_rx_macs` 에 포함되면 RX 역할을 수행한다.
- `server_time_ms` 는 CSI timestamp 정렬 기준으로 사용한다.
- CSI grouping key 는 `current_tx_mac + sequence` 이다.

### TX burst timing

```text
burst_window_ms = guard_time_ms + (packet_count * interval_ms) + cooldown_ms
```

- `cooldown_ms` 는 구현에서 명시적으로 고정해야 한다.
- RPi는 위 값을 기준으로 grouping timeout 을 계산한다.

---

## 1.7 [Down] STOP

- **Transport**: UDP broadcast
- **Port**: `5002`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `cmd` | string | O | 항상 `STOP` | `"STOP"` |

### 예시

```json
{
  "cmd": "STOP"
}
```

### 규칙

- `STOP` 은 active burst 동작을 중단한다.
- `STOP` 은 현재 cycle 의 sync state 를 정리한다.
- `STOP` 자체가 pairing 정보나 `esp_num` 매핑을 삭제하지는 않는다.

---

## 1.8 [Up] CSI Uplink

RX 노드가 CSI 요약 데이터를 RPi로 전송한다.

- **Transport**: UDP broadcast
- **Port**: `5001`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `rx_mac` | string | O | 수신 ESP MAC | `"1c:db:d4:9d:91:5c"` |
| `tx_mac` | string | O | 현재 frame 의 TX MAC | `"1c:db:d4:9d:90:58"` |
| `device_serial` | string | O | 소유 게이트웨이 식별자 | `"RPI-MAC-aa:bb:cc:dd:ee:ff"` |
| `sequence` | integer | O | 802.11 sequence number | `184` |
| `rssi` | integer | O | 수신 신호 세기 | `-42` |
| `timestamp` | string (ISO 8601) | O | UTC timestamp | `"2026-04-29T07:00:00.000Z"` |
| `raw_csi` | array<number> | O | `[I, Q, I, Q, ...]` 배열 | `[12, -4, 15, 8]` |

### 예시

```json
{
  "rx_mac": "1c:db:d4:9d:91:5c",
  "tx_mac": "1c:db:d4:9d:90:58",
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff",
  "sequence": 184,
  "rssi": -42,
  "timestamp": "2026-04-29T07:00:00.000Z",
  "raw_csi": [12, -4, 15, 8]
}
```

### 규칙

- `sequence` 는 필수 필드이다.
- onboarding 완료 후 CSI uplink 는 `device_serial` 을 반드시 포함한다.
- RPi는 자신의 `device_serial` 과 일치하지 않는 uplink 를 폐기한다.
- RPi는 `tx_mac + sequence` 기준으로 frame set 을 그룹핑한다.
- RPi는 `rx_mac` / `tx_mac` 을 `esp_num` 으로 역매핑한다.

---

## 1.8.1 [Down] SET_DEBUG_LOGGING

RPi가 ESP runtime debug logging을 켜고 끄기 위해 보내는 제어 명령입니다.

- **Transport**: UDP broadcast
- **Port**: `5002`

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `cmd` | string | O | 고정값 `SET_DEBUG_LOGGING` | `"SET_DEBUG_LOGGING"` |
| `enabled` | boolean | O | debug logging on/off | `true` |
| `device_serial` | string | O | 게이트웨이 식별자 | `"RPI-MAC-aa:bb:cc:dd:ee:ff"` |

### 예시

```json
{
  "cmd": "SET_DEBUG_LOGGING",
  "enabled": true,
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff"
}
```

### 규칙

- `enabled=true`이면 ESP의 CSI 상세 로그, uplink per-frame 로그, HELLO debug 로그를 활성화합니다.
- `enabled=false`이면 경량 stats 로그 중심으로 유지하고 per-frame detailed log는 비활성화합니다.
- `device_serial`이 현재 게이트웨이와 일치하는 제어만 수용합니다.

---

# [2] 로컬 저장 및 grouping 규격

## 2.1 RPi pairing 저장 규칙

- RPi는 `esp_num <-> mac` 매핑을 저장한다.
- 선택된 initial TX 정보도 저장한다.

### 기본 경로

- pairing: `/tmp/edge-gateway/esp_pairings.json`
- initial TX: `/tmp/edge-gateway/initial_tx.json`

### pairing 저장 예시

```json
{
  "homes": {
    "HOME-A206-T102": {
      "home_id": "HOME-A206-T102",
      "updated_at": "2026-04-29T07:00:00.000Z",
      "mac_mappings": [
        { "esp_num": 1, "mac": "1c:db:d4:9d:90:58" },
        { "esp_num": 2, "mac": "1c:db:d4:9d:91:5c" }
      ]
    }
  }
}
```

### initial TX 저장 예시

```json
{
  "homes": {
    "HOME-A206-T102": {
      "home_id": "HOME-A206-T102",
      "mac": "1c:db:d4:9d:90:58",
      "updated_at": "2026-04-29T07:10:00.000Z"
    }
  }
}
```

---

## 2.2 RPi baseline 최신값 저장 규칙

- 서버가 MQTT `control/baseline` 로 배포한 최신 baseline 값은 RPi에 로컬 저장한다.
- baseline 은 세대당 최신 1개 값만 유효하다.

### 기본 경로

- `${STORE_DIR}/baseline.json`

### baseline 저장 예시

```json
{
  "home_id": "HOME-A206-T102",
  "baseline_version": 3,
  "session_id": "a3f2c1d8-1111-2222-3333-444455556666",
  "calibrated_at": "2026-04-29T07:00:00.000Z",
  "n_links": 6,
  "n_subcarriers": 56,
  "n_modes": 3,
  "mean_amplitude": [[12.3, 15.1], [11.8, 14.9]],
  "environmental_modes": [[0.14, 0.22], [0.09, 0.17], [0.03, 0.11]],
  "mode_energies": [0.452, 0.231, 0.178],
  "variance_explained": 0.861,
  "baseline_eigenvalue_count": 7
}
```

---

## 2.3 RPi baseline raw recording 규칙

`BASELINE_LEARNING` 모드에서는 raw multi-RX CSI 를 로컬에 기록한다.

### 기본 경로

```text
${BASELINE_RECORDINGS_DIR:-${STORE_DIR}/baseline-recordings}/<home_id>/session-YYYYMMDDTHHMMSS/
  session.json
  frames.csi.jsonl
```

### `session.json` 예시

```json
{
  "home_id": "HOME-A206-T102",
  "trigger": "INSTALL",
  "mode": "BASELINE_LEARNING",
  "started_at": "2026-04-29T07:00:00.000Z",
  "freq_mhz": 2412,
  "recording_format": "jsonl",
  "frame_file": "frames.csi.jsonl"
}
```

### `frames.csi.jsonl` 한 줄 예시

```json
{
  "type": "csi_frame",
  "home_id": "HOME-A206-T102",
  "sequence": 184,
  "cycle_index": 1,
  "cycle_tx_mac": "1c:db:d4:9d:90:58",
  "timestamp": "2026-04-29T07:00:00.000Z",
  "freq_mhz": 2412,
  "rssi": -42,
  "tx_mac": "1c:db:d4:9d:90:58",
  "rx_mac": "1c:db:d4:9d:91:5c",
  "tx_esp_num": 1,
  "rx_esp_num": 2,
  "esp_num": 1,
  "link_id": "link_1_to_2",
  "iq": [12, -4, 15, 8]
}
```

---

## 2.4 CSI grouping 결과 모델

RPi는 CSI 입력을 sensing frame set 으로 그룹핑한다.

### Grouping key

- `current_tx_mac`
- `sequence`

### 규칙

- 서로 다른 `sequence` 값은 절대 같은 frame set 으로 묶지 않는다.
- 기대하는 alive RX 노드의 sample 이 모두 도착하면 complete 로 본다.
- timeout 은 `guard_time_ms + (packet_count * interval_ms) + 500` 기준으로 계산한다.
- timeout 이전에 모든 sample 이 도착하지 않으면 control 판단에서는 폐기하고, 필요 시 diagnostic 용 partial 기록만 남긴다.

### 권장 결과 모델

```json
{
  "tx_esp_num": 1,
  "sequence": 184,
  "rx_samples": {
    "2": { "rssi": -42, "raw_csi": [12, -4] },
    "3": { "rssi": -40, "raw_csi": [10, -3] }
  }
}
```

---

## [3] 비고

- `BUTTON_EVENT` 가 표준 pairing 이벤트이다.
- `PAIRING_SIGNAL` 은 legacy 호환 대상일 뿐 신규 표준은 아니다.
- D2D payload 의 MAC 필드는 항상 순수 MAC 문자열을 사용한다.
- 저장용 식별자(`RPI-MAC-*`, `ESP-MAC-*`)와 on-wire MAC 필드는 구분한다.
