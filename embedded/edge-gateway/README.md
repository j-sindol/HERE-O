# edge-gateway

RPi-side gateway for MQTT control, ESP discovery, CSI uplink intake, pairing persistence, and baseline upload.

## Run

```bash
cd embedded/edge-gateway
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/main.py
```

Current repo note:

- `main.py` runs the gateway process itself.
- Wi-Fi/AP setup should be prepared with `scripts/start_ap.sh` or an equivalent NetworkManager/systemd step.

`main.py` 시작 시 `watch_csi_ap.sh`가 자동으로 백그라운드 실행됩니다.

## systemd 등록 (배포용 RPi)

부팅 시 자동 시작이 필요한 경우 아래와 같이 서비스를 등록합니다.

```bash
sudo nano /etc/systemd/system/edge-gateway.service
```

```ini
[Unit]
Description=Edge Gateway
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/pi/S14P31A206/embedded/edge-gateway
ExecStartPre=/bin/bash /home/pi/S14P31A206/embedded/edge-gateway/scripts/start_ap.sh
ExecStart=/home/pi/S14P31A206/embedded/edge-gateway/.venv/bin/python src/main.py
Restart=on-failure
RestartSec=5
User=root
EnvironmentFile=/home/pi/S14P31A206/embedded/edge-gateway/.env

[Install]
WantedBy=multi-user.target
```

경로는 실제 RPi 경로로 수정하세요.

```bash
sudo systemctl daemon-reload
sudo systemctl enable edge-gateway   # 부팅 시 자동 시작
sudo systemctl start edge-gateway    # 즉시 시작
sudo journalctl -u edge-gateway -f   # 로그 확인
```

## Structure

```text
src/
  main.py
  app/
    main.py
  core/
    config.py
    state.py
    store.py
  nodes/
    node_discovery.py
    node_registry.py
    node_tracker.py
    pairing_manager.py
    role_controller.py
  pipeline/
    csi_receiver.py
    inference.py
  uplink/
    mqtt_client.py
    ws_uploader.py

scripts/
  start_ap.sh
  test_mqtt_publish.py
```

## Current Network Model

The current embedded design assumes two separate RPi network roles:

- `eth0`
  - MQTT / server / external network
- `wlan0`
  - ESP local AP network only
  - must attach to `CSI_TEST_AP`
  - receives ESP broadcast traffic on UDP `9000` and `5001`

This split is important because the Python gateway does not fully manage Wi-Fi/AP setup by itself. Prepare `wlan0` with `scripts/start_ap.sh` or an equivalent NetworkManager/systemd step before relying on ESP traffic.

## wlan0 Setup

Current repo note:

- `connect_csi_ap.sh` and `watch_csi_ap.sh` are not present in this repository.
- Use `start_ap.sh` as the documented script, or replace it with your own NetworkManager/systemd automation.

RPi는 두 개의 네트워크 인터페이스를 사용합니다:

- `eth0`: MQTT / 서버 / 외부 네트워크
- `wlan0`: ESP AP 전용 (`CSI_TEST_AP`)

### 최초 1회 프로파일 등록

TX ESP가 없어도 실행 가능합니다. TX가 없으면 프로파일만 등록하고 연결은 건너뜁니다.

```bash
cd embedded/edge-gateway/scripts
chmod +x start_ap.sh
sudo ./start_ap.sh
```

systemd 서비스 등록 시 `ExecStartPre`로 자동 실행됩니다.

### 자동 재연결

`main.py`가 시작할 때 `watch_csi_ap.sh`를 백그라운드로 자동 실행합니다.

- 5초마다 `wlan0` SSID 확인
- `CSI_TEST_AP`가 아니면 `connect_csi_ap.sh` 호출하여 재연결
- TX가 바뀌어 AP가 교체되면 자동으로 새 AP에 연결

연결 확인:

```bash
iwgetid -r wlan0
ip addr show wlan0
```

### CTRL_BROADCAST 자동 결정

broadcast 주소는 `wlan0`의 현재 IP에서 자동으로 계산됩니다. `.env`에 별도 설정 불필요합니다.
`wlan0`가 연결되지 않은 경우 fallback으로 `255.255.255.255`를 사용합니다.

Repository status note:

- This repository documents `start_ap.sh` as the AP setup entrypoint.
- Older references to `connect_csi_ap.sh` or `watch_csi_ap.sh` in this README should be treated as outdated.
- If automatic AP recovery is required, implement it with NetworkManager or a separate systemd unit around `start_ap.sh`.

## Pairing Model

Pairing is one-time logical registration, not per-switch re-registration.

- FE defines `esp_num` order
- all ESP boards boot as `RX`
- user presses the BOOT button in FE order
- the button press emits `BUTTON_EVENT(mac=...)` and reboots the ESP as `TX` (NVS에 TX 저장됨)
- ESP가 TX로 부팅 후 `pairing_tx` NVS 플래그가 있으면 3초 후 `BUTTON_EVENT` 재전송 (RPi가 최초 전송을 놓친 경우 대비)
- RPi는 활성 페어링 중(`_active=True`) 미등록 TX HELLO를 자동으로 페어링 처리 (`BUTTON_EVENT` 유실 대응)
- RPi immediately sends persistent `SET_ROLE -> RX` to return that board to `RX` (3회 재시도)
- if that board keeps advertising `HELLO(role=TX)`, RPi retries `SET_ROLE -> RX`
- pairing does not require `layout` in advance; `esp_num` is assigned sequentially as `1, 2, 3, ...`
- result is persisted in `/var/lib/edge-gateway/esp_pairings.json`
- button-driven `RX -> TX` 는 NVS에 TX가 저장되지만, RPi의 `SET_ROLE RX (persist=true)` 가 덮어씀
- initial TX selection is persistent and is stored in NVS

After that:
- TX/RX may switch many times
- `wlan0` may need to reconnect to the currently active TX AP
- pairing data remains valid unless hardware changes

After the last board is paired:
- all boards are back in `RX`
- press the BOOT button once more on any paired board
- that board becomes the initial `TX`
- RPi keeps it as `TX`
- later `START_SCAN` uses the already selected `TX` as the starting point

## Operational Sequence

### 최초 세팅 (RPi 1회)

```bash
sudo ./scripts/connect_csi_ap.sh   # nmcli 프로파일 등록 (TX 없어도 OK)
```

systemd 등록 시 이 단계도 자동화됩니다.

### 운영 순서

1. ESP 펌웨어 플래시 (`idf.py -p COM3 flash monitor`)
2. `python src/main.py` 실행 (또는 systemd 자동 시작)
3. MQTT로 `home-assignment` 발행 → RPi가 자동으로 pairing armed
4. BOOT 버튼을 FE 순서대로 눌러 페어링 진행
5. 마지막으로 이미 페어링된 ESP 버튼 한 번 더 → initial TX 선택
6. FIRE / RESCUE / BASELINE 모드 제어

## Debug Signals

RPi log checkpoints:
- `node discovery listening on :9000`
- `home_id: ...`
- `pairing armed (...)`
- `node registered: ...`
- `paired esp_num=... -> mac=...`
- `initial TX selected: esp_num=... mac=...`
- `pairing restored (...)`

ESP log checkpoints:
- `HELLO: {...}`
- `BUTTON_EVENT: {...}`
- CSI enable step logs

## Identity Model

- FE / layout / inference use `esp_num`
- RPi stores `esp_num <-> mac` after one-time pairing
- ESP device-to-device control uses canonical device `mac`
- manual integer `node_id` is no longer part of the control path

## Notes

- If `node registered` never appears, check `wlan0` first.
- If `wlan0` is not attached to `CSI_TEST_AP`, ESP broadcast discovery and CSI uplink will not reach the RPi.
- MQTT success on `eth0` does not imply ESP UDP traffic is reachable.

## Baseline Recording

When the gateway enters `BASELINE_LEARNING`, it now uploads CSI to the baseline WebSocket and also stores raw multi-RX CSI locally on the RPi.

Local recordings are written under:

```text
${BASELINE_RECORDINGS_DIR:-${STORE_DIR}/baseline-recordings}/<home_id>/session-YYYYMMDDTHHMMSS/
  session.json
  frames.csi.jsonl
```

Each frame keeps `tx_mac`, `rx_mac`, `tx_esp_num`, `rx_esp_num`, `link_id`, `iq`, `rssi`, and `timestamp`, so baseline capture can be replayed or inspected offline even when one TX is observed by multiple RX nodes.

## Collection UI

The gateway also exposes a small local UI for AI dataset collection guidance and
sidecar label events. This is attached to the existing ESP -> RPi CSI flow; it
does not change CSI packets or raw CSI records.

```text
http://<rpi-ip>:8765
```

Configuration:

```env
COLLECTION_UI_ENABLED=true
COLLECTION_UI_HOST=0.0.0.0
COLLECTION_UI_PORT=8765
COLLECTION_EVENT_GUARD_SECONDS=15
```

The UI does not modify CSI frames. It writes append-only events beside the raw CSI files:

```text
${RAW_CSI_COLLECTIONS_DIR}/service_raw/<room_id>/<YYYYMMDD>/
  run_meta.json
  csi_stream_0001.jsonl
  events.jsonl
```

Runtime flow:

```text
1. ESP nodes keep sending CSI to the RPi.
2. edge-gateway writes raw CSI to csi_stream_*.jsonl.
3. The operator opens http://<rpi-ip>:8765 from a PC/tablet.
4. The operator starts a guided scenario or records quick events.
5. The UI appends timestamped labels to events.jsonl in the same run directory.
6. AI dataset builders join csi_stream_*.jsonl + events.jsonl by UTC timestamp.
```

Guided scenarios currently available:

- `m1_occupancy_basic`: vacant, entry, occupied static, exit, vacant-after-exit.
- `m3_location_3x3`: one person standing on grid labels `0..8`.
- `m3_location_2x2`: one person standing on small-room grid labels `0..3`.
- `m2_breathing_basic`: normal, deep, hold, and recovery breathing labels.
- `baseline_duration_sweep`: checkpoint labels for 10m, 30m, 1h, 3h, 6h, 12h, 24h, and 72h baseline comparisons.

Use it to mark operator events:

- `vacant_start`: empty room segment for M1 baseline/vacant data.
- `person_entered` / `person_exited`: occupancy transitions.
- `location_grid_0` ... `location_grid_8`: M3 3x3 location labels.
- `location_grid_2x2_0` ... `location_grid_2x2_3`: M3 2x2 small-room labels.
- `breathing_normal` / `breathing_deep` / `breathing_hold`: M2 breathing labels.
- `bad_segment`: exclude noisy or invalid intervals during dataset conversion.

Every event includes UTC timestamp, `run_id`, `session_id`, scenario/step metadata
when a guided session is active, room/home id, current gateway mode, active RX
nodes, registered ESP nodes, label source, raw CSI file summary, optional
`collection_room_alias`, `door_position`, `location_schema`, `grid_shape`, and a
transition guard. Dataset builders should join `events.jsonl` with `csi_stream_*.jsonl` by
timestamp and exclude frames around transitions using `transition_guard_seconds`.

`collection_room_alias` is an operator-facing label for collection review. The
actual raw storage path still follows `RAW_CSI_ROOM_ID` / current `room_id`, so
do not use the UI room selector to mix two physical rooms into one raw run.
