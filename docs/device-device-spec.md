# Device-Device Spec

## 1. 목적

본 문서는 occupancy sensing 스택에서 ESP 노드와 RPi edge gateway 사이의 최종 통신 명세를 정의한다.

본 문서는 다음을 다룬다.

- provisioning / onboarding
- discovery
- pairing
- role control
- TX burst control
- CSI uplink

본 문서는 구현 메모가 아니라 최종 프로토콜 명세이다.
따라서 payload 구조와 필드 의미는 이 문서를 기준으로 합의한다.

## 2. 식별자 모델

시스템에는 서로 역할이 다른 식별자가 존재한다.

### 2.1 물리 식별자

물리 식별자는 canonical ESP MAC 주소이다.

규칙:

- 모든 ESP는 자신의 canonical MAC 주소를 기준으로 식별된다.
- TX/RX 역할이 변경되어도 제어 및 식별에 사용하는 MAC 주소는 바뀌지 않는다.
- 재부팅 이후에도 동일한 canonical MAC 주소를 유지해야 한다.

### 2.2 논리 식별자

논리 배치 식별자는 `esp_num` 이다.

규칙:

- `esp_num` 은 pairing 과정에서 RPi가 할당한다.
- `esp_num` 은 FE, layout, inference, reporting 에서 사용하는 논리 노드 번호이다.
- ESP 펌웨어는 별도의 수동 `node_id` 를 요구하지 않는다.

### 2.3 게이트웨이 소유 식별자

게이트웨이 소유 식별자는 `device_serial` 이다.

규칙:

- `device_serial` 포맷은 `RPI-MAC-{lowercase mac}` 이다.
- 예시: `RPI-MAC-aa:bb:cc:dd:ee:ff`
- RPi는 `device_serial` 비교 시 대소문자를 구분하지 않는다.
- 내부 저장 및 비교 시 lowercase normalize 기준으로 처리한다.

### 2.4 저장용 ESP 식별자

ESP 측 저장용 파생 식별자는 `ESP-MAC-{lowercase mac}` 포맷을 사용할 수 있다.

규칙:

- 예시: `ESP-MAC-1c:db:d4:9d:91:5c`
- 저장 및 비교는 lowercase normalize 기준으로 처리한다.
- 단, D2D payload 에서는 이 포맷을 사용하지 않는다.

### 2.5 D2D payload 의 MAC 표기 규칙

규칙:

- D2D payload 의 `mac` 계열 필드는 모두 순수 MAC 문자열을 사용한다.
- 포맷은 `aa:bb:cc:dd:ee:ff` 이다.
- 적용 대상 예시:
  - `mac`
  - `target_mac`
  - `current_tx_mac`
  - `current_rx_macs`
  - `rx_mac`
  - `tx_mac`

## 3. 네트워크 역할

### 3.1 RPi

- `eth0`
  - MQTT / server / 외부 네트워크
- `wlan0`
  - ESP 전용 고정 AP 네트워크
  - RPi가 AP를 열고 유지한다.

### 3.2 ESP

- 기본 부팅 역할은 `RX` 이다.
- 모든 ESP는 RPi가 유지하는 고정 AP에 접속한다.
- TX/RX 는 AP 소유 역할이 아니라 sensing 역할이다.
- 한 시점에 1개의 ESP가 current TX 가 될 수 있다.
- 나머지 alive ESP는 RX 역할을 수행한다.

## 4. 전송 규칙

### 4.1 공통 규칙

- discovery / provisioning / pairing 이벤트는 UDP broadcast 기반으로 송수신한다.
- role control 은 UDP broadcast 기반으로 송수신한다.
- CSI uplink 는 UDP broadcast 기반으로 송신한다.
- 모든 JSON payload 는 UTF-8 인코딩을 사용한다.
- timestamp 필드는 ISO 8601 UTC 문자열을 사용한다.
- 서버 시간 동기용 필드는 Unix milliseconds 를 사용한다.

### 4.2 포트 규칙

- discovery / provisioning / pairing: `9000`
- CSI uplink: `5001`
- role control: `5002`

## 5. Provisioning / Onboarding

신규 ESP는 provisioning 과 pairing 을 하나의 onboarding 단계로 처리한다.

### 5.1 PROVISION_AND_PAIR_REQUEST

- Transport: UDP broadcast
- Port: `9000`

Payload:

```json
{
  "type": "PROVISION_AND_PAIR_REQUEST",
  "mac": "1c:db:d4:9d:91:5c"
}
```

필드:

- `type`
  - 항상 `PROVISION_AND_PAIR_REQUEST`
- `mac`
  - 신규 ESP의 canonical MAC

규칙:

- unprovisioned ESP만 전송한다.
- 유효한 응답을 받을 때까지 재전송할 수 있다.
- RPi는 요청을 수신하면 다음 사용 가능한 `esp_num` 을 할당한다.

### 5.2 PROVISION_AND_PAIR_RESPONSE

- Transport: UDP broadcast
- Port: `9000`

Payload:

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

필드:

- `type`
  - 항상 `PROVISION_AND_PAIR_RESPONSE`
- `mac`
  - 응답 대상 ESP의 canonical MAC
- `ssid`
  - RPi 고정 AP SSID
- `password`
  - RPi 고정 AP password
- `bssid`
  - RPi AP BSSID
- `device_serial`
  - 소유 게이트웨이 식별자
- `esp_num`
  - RPi가 할당한 논리 노드 번호

규칙:

- ESP는 `mac` 가 자기 자신과 일치하는 응답만 수용한다.
- ESP는 `ssid`, `password`, `bssid`, `device_serial`, `esp_num` 을 저장한다.
- onboarding 완료 후 ESP는 `HELLO(role=RX, mac)` 를 송신한다.

## 6. Discovery

ESP 노드는 자신의 상태를 RPi에 주기적으로 광고한다.

### 6.1 HELLO

- Transport: UDP broadcast
- Port: `9000`

Payload:

```json
{
  "type": "HELLO",
  "role": "RX",
  "mac": "1c:db:d4:9d:91:5c"
}
```

필드:

- `type`
  - 항상 `HELLO`
- `role`
  - `TX` 또는 `RX`
- `mac`
  - canonical ESP MAC

규칙:

- `HELLO` 는 상태 광고용 메시지이다.
- `HELLO` 단독으로는 pairing 의 사용자 의도를 증명하지 않는다.
- onboarding 완료 후 RPi는 소유되지 않은 ESP의 `HELLO` 를 제어 대상으로 사용하지 않는다.

## 7. Pairing 이벤트

사용자가 BOOT 버튼을 누르면 ESP는 pairing / TX 선택 의도를 알리는 이벤트를 송신한다.

### 7.1 BUTTON_EVENT

- Transport: UDP broadcast
- Port: `9000`

Payload:

```json
{
  "type": "BUTTON_EVENT",
  "mac": "1c:db:d4:9d:91:5c",
  "device_serial": "RPI-MAC-aa:bb:cc:dd:ee:ff",
  "action": "PAIR_OR_SELECT_TX"
}
```

필드:

- `type`
  - 항상 `BUTTON_EVENT`
- `mac`
  - canonical ESP MAC
- `device_serial`
  - 소유 게이트웨이 식별자
- `action`
  - 현재는 `PAIR_OR_SELECT_TX`

규칙:

- `BUTTON_EVENT` 는 사용자 의도를 전달한다.
- RPi는 `BUTTON_EVENT(mac)` 와 직후의 `HELLO(role=TX, mac)` 를 함께 확인한 뒤 pairing 또는 initial TX selection 으로 처리한다.
- ESP는 버튼 입력을 debounce 처리해야 한다.
- onboarding 이전에는 `device_serial` 이 비어 있거나 생략될 수 있다.
- onboarding 이후에는 저장된 `device_serial` 을 포함해야 한다.

## 8. Pairing Flow

pairing 은 순차적이고 버튼 기반으로 동작한다.

### 8.1 가정

- 모든 ESP는 기본적으로 `RX` 로 시작한다.
- pairing 이전에 layout 이 필수는 아니다.
- RPi는 pairing 순서대로 `esp_num = 1, 2, 3, ...` 을 할당한다.

### 8.2 신규 보드 onboarding + pairing

1. ESP가 `UNPROVISIONED` 상태로 부팅한다.
2. 사용자가 BOOT 버튼을 누른다.
3. ESP가 `PROVISION_AND_PAIR_REQUEST(mac)` 를 전송한다.
4. RPi가 `PROVISION_AND_PAIR_RESPONSE(...)` 를 반환한다.
5. ESP가 응답 내용을 저장한다.
6. ESP가 `HELLO(role=RX, mac)` 를 전송한다.
7. RPi가 `esp_num <-> mac` 매핑을 저장한다.

### 8.3 이미 onboarding 된 보드 pairing

1. 사용자가 새 ESP의 BOOT 버튼을 누른다.
2. ESP가 `BUTTON_EVENT(mac)` 를 전송한다.
3. ESP가 `HELLO(role=TX, mac)` 를 전송한다.
4. RPi가 새 MAC 으로 판단하면 다음 `esp_num` 을 할당한다.
5. RPi가 `SET_ROLE(target_mac, RX, persist=true)` 를 전송한다.
6. ESP는 `RX` 로 복귀한다.

### 8.4 Initial TX selection

1. 사용자가 이미 paired 된 ESP의 BOOT 버튼을 누른다.
2. ESP가 `BUTTON_EVENT(mac)` 를 전송한다.
3. ESP가 `HELLO(role=TX, mac)` 를 전송한다.
4. RPi가 해당 MAC 을 initial TX 로 확정한다.
5. 이후 baseline / scan cycle 에서 해당 노드를 시작 TX 로 사용할 수 있다.

## 9. Role Control

RPi는 UDP broadcast 로 ESP의 sensing role 을 제어한다.

### 9.1 SET_ROLE

- Transport: UDP broadcast
- Port: `5002`

Payload:

```json
{
  "cmd": "SET_ROLE",
  "target_mac": "1c:db:d4:9d:91:5c",
  "role": "RX",
  "persist": true
}
```

필드:

- `cmd`
  - 항상 `SET_ROLE`
- `target_mac`
  - 대상 ESP의 canonical MAC
- `role`
  - `TX` 또는 `RX`
- `persist`
  - 저장 여부

규칙:

- ESP는 `target_mac` 이 자기 MAC 과 일치할 때만 적용한다.
- 일시적인 `RX -> TX` 승격은 `persist=false` 를 사용한다.
- initial TX selection 과 일반 운용 role 변경은 `persist=true` 를 사용한다.

### 9.2 SWITCH_ROLE

- Transport: UDP broadcast
- Port: `5002`

Payload:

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

필드:

- `cmd`
  - 항상 `SWITCH_ROLE`
- `current_tx_mac`
  - 현재 CSI cycle 의 TX MAC
- `current_rx_macs`
  - 같은 cycle 에 참여하는 RX MAC 목록
- `packet_count`
  - TX burst 전송 패킷 수
- `interval_ms`
  - burst 전송 간격
- `guard_time_ms`
  - burst 시작 전 guard time
- `server_time_ms`
  - RPi 기준 Unix milliseconds

규칙:

- 자기 MAC 이 `current_tx_mac` 이면 TX 역할을 수행한다.
- 자기 MAC 이 `current_rx_macs` 에 포함되면 RX 역할을 수행한다.
- `server_time_ms` 는 CSI timestamp 정렬 기준으로 사용한다.
- CSI grouping key 는 `current_tx_mac + sequence` 이다.

### 9.3 STOP

- Transport: UDP broadcast
- Port: `5002`

Payload:

```json
{
  "cmd": "STOP"
}
```

규칙:

- `STOP` 은 active burst 동작을 중단한다.
- `STOP` 은 현재 cycle 의 sync state 를 정리한다.
- `STOP` 자체가 pairing 정보나 `esp_num` 매핑을 삭제하지는 않는다.

## 10. CSI Uplink

RX 노드는 CSI 요약 데이터를 RPi로 전송한다.

### 10.1 CSI payload

- Transport: UDP broadcast
- Port: `5001`

Payload:

```json
{
  "rx_mac": "1c:db:d4:9d:91:5c",
  "tx_mac": "1c:db:d4:9d:90:58",
  "sequence": 417,
  "rssi": -42,
  "timestamp": "2026-04-29T07:00:00.000Z",
  "raw_csi": [12, -4, 15, 8]
}
```

필드:

- `rx_mac`
  - 수신 ESP의 canonical MAC
- `tx_mac`
  - 현재 frame 의 송신 TX MAC
- `sequence`
  - 802.11 sequence number
- `rssi`
  - 수신 신호 세기
- `timestamp`
  - ISO 8601 UTC timestamp
- `raw_csi`
  - `[I, Q, I, Q, ...]` 평탄화 배열

규칙:

- `sequence` 는 필수 필드이다.
- RPi는 `tx_mac + sequence` 기준으로 CSI frame 을 그룹핑한다.
- RPi는 `rx_mac` / `tx_mac` 을 `esp_num` 으로 역매핑한다.
- FE / inference 는 ESP가 직접 `esp_num` 을 payload 에 넣을 필요가 없다.

## 11. 상태 저장

### 11.1 ESP 저장 규칙

- 기본 role 은 `RX` 이다.
- provisioning 결과(`device_serial`, `esp_num`, AP 정보)는 저장한다.
- role 저장 정책은 `persist` 값에 따른다.

### 11.2 RPi 저장 규칙

- RPi는 `esp_num <-> mac` 매핑을 저장한다.
- RPi는 필요 시 initial TX 정보도 저장할 수 있다.

## 12. 비고

- `PAIRING_SIGNAL` 은 legacy 호환 대상일 뿐, 최종 명세의 표준 pairing 이벤트는 `BUTTON_EVENT` 이다.
- D2D payload 의 MAC 필드는 항상 순수 MAC 문자열을 사용한다.
- 저장용 식별자 포맷(`RPI-MAC-*`, `ESP-MAC-*`)과 on-wire MAC 필드는 구분한다.
