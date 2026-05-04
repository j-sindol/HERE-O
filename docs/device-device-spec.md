# Device-Device Spec

## 1. Scope

This document describes the current device-to-device protocol used between:

- ESP occupancy nodes
- RPi edge gateway

It focuses on:

- discovery
- pairing
- role control
- CSI uplink

## 2. Identity Model

There are two different identifiers in the system.

### 2.1 Physical identity

Physical device identity is the canonical ESP MAC address.

Rules:

- Every ESP must identify itself with a stable canonical MAC.
- The MAC used for control must not change when the role changes between TX and RX.
- The MAC used for control must survive reboot.

### 2.2 Logical identity

Logical placement identity is `esp_num`.

Rules:

- `esp_num` is assigned by the RPi during pairing.
- `esp_num` is used by FE, layout, inference, and reporting.
- ESP firmware does not require a manually assigned integer `node_id`.

## 3. Network Roles

### 3.1 RPi

- `eth0`
  - MQTT / server / external network
- `wlan0`
  - ESP local AP network only
  - must attach to `CSI_TEST_AP`

### 3.2 ESP

- default boot role: `RX`
- local button press may promote a node from `RX` to `TX`
- current `TX` opens `CSI_TEST_AP`
- `RX` nodes connect to the current `TX` AP

## 4. Discovery

ESP nodes periodically advertise themselves to the RPi over UDP broadcast.

- Transport: UDP broadcast
- Port: `9000`

### HELLO payload

```json
{
  "type": "HELLO",
  "role": "RX",
  "mac": "1C:DB:D4:9D:91:5C"
}
```

Fields:

- `type`
  - always `HELLO`
- `role`
  - `TX` or `RX`
- `mac`
  - canonical device MAC

Rules:

- `HELLO` is state advertisement only.
- `HELLO` alone must not be used as proof of button intent during pairing.

## 5. Button Event

When the user presses the BOOT button on an ESP, the ESP first emits a button event.

- Transport: UDP broadcast
- Port: `9000`

### BUTTON_EVENT payload

```json
{
  "type": "BUTTON_EVENT",
  "mac": "1C:DB:D4:9D:91:5C",
  "action": "PAIR_OR_SELECT_TX"
}
```

Fields:

- `type`
  - always `BUTTON_EVENT`
- `mac`
  - canonical device MAC
- `action`
  - currently `PAIR_OR_SELECT_TX`

Rules:

- `BUTTON_EVENT` communicates user intent.
- RPi should require both:
  - `BUTTON_EVENT(mac)`
  - followed by `HELLO(role=TX, mac)`
  before confirming pairing or initial TX selection.
- ESP should debounce button input locally.

## 6. Pairing Flow

Pairing is sequential and button-driven.

### 6.1 Pairing assumptions

- All ESP boards start in `RX`
- Pairing does not require layout in advance
- RPi assigns `esp_num = 1, 2, 3, ...` in the order boards are paired

### 6.2 Pairing sequence

1. User presses BOOT on a new ESP
2. ESP sends `BUTTON_EVENT(mac)`
3. ESP reboots locally into `TX`
4. RPi sees `HELLO(role=TX, mac)`
5. If MAC is new:
   - assign next `esp_num`
   - persist `esp_num <-> mac`
   - send persistent `SET_ROLE(target_mac, RX, persist=true)`
6. ESP reboots back to `RX`

### 6.3 Initial TX selection

After at least one board is paired:

1. User presses BOOT on an already paired ESP
2. ESP sends `BUTTON_EVENT(mac)`
3. ESP reboots into `TX`
4. RPi sees `HELLO(role=TX, mac)`
5. If:
   - MAC is already paired
   - and that MAC has already been observed restored as `RX`
   then RPi interprets it as initial TX selection
6. RPi persists that board as `TX`
7. That board remains `TX`

## 7. Role Control

RPi controls ESP roles through UDP broadcast.

- Transport: UDP broadcast
- Port: `5002`

There are two role-control commands.

### 7.1 SET_ROLE

Used mainly during pairing to return a paired temporary TX node back to RX.

```json
{
  "cmd": "SET_ROLE",
  "target_mac": "1C:DB:D4:9D:91:5C",
  "role": "RX",
  "persist": true
}
```

Fields:

- `cmd`
  - `SET_ROLE`
- `target_mac`
  - canonical device MAC of the target ESP
- `role`
  - `TX` or `RX`
- `persist`
  - whether the target role should be written to NVS

Rules:

- ESP ignores `SET_ROLE` unless `target_mac` matches its own MAC.
- Button-driven temporary `RX -> TX` promotion must use `persist=false`.
- Initial TX selection and normal operating roles should use `persist=true`.
- If current role already equals requested role and `persist=true`, ESP should still ensure the role is written to NVS.

### 7.2 SWITCH_ROLE

Used for normal TX/RX switching during operation.

```json
{
  "cmd": "SWITCH_ROLE",
  "current_tx_mac": "1C:DB:D4:9D:90:58",
  "current_rx_macs": [
    "1C:DB:D4:9D:91:5C",
    "1C:DB:D4:9D:92:60"
  ],
  "packet_count": 100,
  "interval_ms": 10,
  "guard_time_ms": 3,
  "server_time_ms": 1714360000000
}
```

Fields:

- `cmd`
  - `SWITCH_ROLE`
- `current_tx_mac`
  - MAC of the TX node
- `current_rx_macs`
  - list of RX node MACs
- `packet_count`
  - TX burst packet count
- `interval_ms`
  - TX burst interval
- `guard_time_ms`
  - guard time before burst
- `server_time_ms`
  - RPi wall-clock time in Unix milliseconds

Rules:

- ESP compares payload MACs against its own MAC.
- If own MAC equals `current_tx_mac`, it becomes TX.
- If own MAC is listed in `current_rx_macs`, it becomes RX.
- `server_time_ms` is used to align CSI timestamps with RPi time.

## 8. CSI Uplink

RX nodes send CSI summaries upstream to the RPi.

- Transport: UDP broadcast
- Port: `5001`

### CSI payload

```json
{
  "rx_mac": "1C:DB:D4:9D:91:5C",
  "tx_mac": "1C:DB:D4:9D:90:58",
  "rssi": -42,
  "timestamp": "2026-04-29T07:00:00.000Z",
  "raw_csi": [12, -4, 15, 8]
}
```

Fields:

- `rx_mac`
  - canonical MAC of the RX node
- `tx_mac`
  - canonical MAC / expected transmitter identity
- `rssi`
  - received signal strength
- `timestamp`
  - ISO 8601 UTC timestamp
- `raw_csi`
  - flattened `[I, Q, I, Q, ...]` array

Rules:

- RPi maps `rx_mac` and `tx_mac` back to `esp_num`.
- FE / inference do not need integer node IDs from ESP.

## 9. Persistence

ESP role persistence rules:

- default role is `RX`
- button-driven temporary pairing TX must not be persisted
- persistent `SET_ROLE(TX)` for initial TX selection must be stored in NVS
- normal `SWITCH_ROLE` transitions are stored in NVS
- persistent `SET_ROLE(RX)` may be used to explicitly restore default RX state

RPi stores pairing locally.

Current default path:

- `/tmp/edge-gateway/esp_pairings.json`

Example:

```json
{
  "homes": {
    "HOME-A206-T102": {
      "home_id": "HOME-A206-T102",
      "updated_at": "2026-04-29T07:00:00.000Z",
      "mac_mappings": [
        { "esp_num": 1, "mac": "1C:DB:D4:9D:90:58" },
        { "esp_num": 2, "mac": "1C:DB:D4:9D:91:5C" }
      ]
    }
  }
}
```

## 10. Notes

- Older docs that mention manual integer `node_id` are stale.
- Older docs that mention `PAIRING_SIGNAL` as the only pairing indicator are stale.
- Current implementation uses `BUTTON_EVENT + HELLO(role=TX)` pairing confirmation.
