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
ExecStartPre=/bin/bash /home/pi/S14P31A206/embedded/edge-gateway/scripts/connect_csi_ap.sh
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
  connect_csi_ap.sh
  watch_csi_ap.sh
```

## Rotation Settings

Current tuning constants:

```python
TX_ROTATION_TRIGGER = "time"
TX_ROTATION_INTERVAL_S = 0
TX_ROTATION_FRAME_THRESHOLD = 400
BASELINE_DURATION_PER_TX_S = 60.0
```

These values are public runtime tuning parameters, not secrets. They are currently defined in [config.py](C:\Users\SSAFY\Desktop\SSAFY_14_yujin\3_free_PJT\0_dev\S14P31A206\embedded\edge-gateway\src\core\config.py).

Rotation policy:

- `TX_ROTATION_TRIGGER=time`
  - rotate by elapsed time
  - if `TX_ROTATION_INTERVAL_S=0`, the gateway derives the interval from burst time plus reboot/handoff budget
- `TX_ROTATION_TRIGGER=frames`
  - rotate after the current TX has produced enough CSI frames received by the RPi
  - tune with `TX_ROTATION_FRAME_THRESHOLD`

## Current Network Model

The current embedded design assumes two separate RPi network roles:

- `eth0`
  - MQTT / server / external network
- `wlan0`
  - ESP local AP network only
  - must attach to `CSI_TEST_AP`
  - receives ESP broadcast traffic on UDP `9000` and `5001`

This split is important because the Python gateway does not manage Wi-Fi association by itself.

## wlan0 Setup

RPi는 두 개의 네트워크 인터페이스를 사용합니다:

- `eth0`: MQTT / 서버 / 외부 네트워크
- `wlan0`: ESP AP 전용 (`CSI_TEST_AP`)

### 최초 1회 프로파일 등록

TX ESP가 없어도 실행 가능합니다. TX가 없으면 프로파일만 등록하고 연결은 건너뜁니다.

```bash
cd embedded/edge-gateway/scripts
chmod +x connect_csi_ap.sh watch_csi_ap.sh
sudo ./connect_csi_ap.sh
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
- result is persisted in `/tmp/edge-gateway/esp_pairings.json`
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

Baseline session behavior:

- trigger topic: `hereo/{home_id}/control/system`
- trigger payload: `{ "command": "START_SCAN", "mode": "BASELINE_LEARNING" }`
- gateway behavior:
  - opens the baseline WebSocket session
  - uploads raw CSI frames to the server
  - stores the same frames locally on the RPi
  - keeps the session alive for approximately `number_of_tx_nodes * BASELINE_DURATION_PER_TX_S`
  - returns to `IDLE` after the session ends

Baseline final values are not computed on the RPi.

- the GPU/server computes the baseline after the WebSocket upload finishes
- the server later publishes the final result on MQTT `hereo/{home_id}/control/baseline`

Local recordings are written under:

```text
${BASELINE_RECORDINGS_DIR:-${STORE_DIR}/baseline-recordings}/<home_id>/session-YYYYMMDDTHHMMSS/
  session.json
  frames.csi.jsonl
```

Each frame keeps `tx_mac`, `rx_mac`, `tx_esp_num`, `rx_esp_num`, `link_id`, `iq`, `rssi`, and `timestamp`, so baseline capture can be replayed or inspected offline even when one TX is observed by multiple RX nodes.
