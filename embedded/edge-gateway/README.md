# edge-gateway

RPi-side gateway for MQTT control, ESP discovery, CSI uplink intake, pairing persistence, and baseline upload.

## Run

```bash
pip install -r requirements.txt
python src/main.py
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

## Current Network Model

The current embedded design assumes two separate RPi network roles:

- `eth0`
  - MQTT / server / external network
- `wlan0`
  - ESP local AP network only
  - must attach to `CSI_TEST_AP`
  - receives ESP broadcast traffic on UDP `9000` and `5001`

This split is important because the Python gateway does not manage Wi-Fi association by itself.

## Important Limitation

`edge-gateway` does not automatically reconnect `wlan0` to the current TX ESP AP in Python code.

What the application does:
- listens on UDP `9000` for `HELLO` and `BUTTON_EVENT`
- listens on UDP `5001` for CSI uplink
- sends `SWITCH_ROLE` / `STOP` via UDP broadcast `5002`
- connects to MQTT through the configured external path

What the application does not do:
- scan Wi-Fi networks
- attach `wlan0` to `CSI_TEST_AP`
- recover `wlan0` after AP handoff on TX switching

That part must currently be handled by OS-level tooling or helper scripts.

## wlan0 Setup

Use the helper scripts under `scripts/`.

One-time / manual connect:

```bash
cd embedded/edge-gateway/scripts
chmod +x connect_csi_ap.sh watch_csi_ap.sh
./connect_csi_ap.sh
```

Check connection:

```bash
iwgetid -r wlan0
ip addr show wlan0
```

Expected:
- SSID is `CSI_TEST_AP`
- `wlan0` has an IPv4 address from the current TX AP

Auto-reconnect watcher:

```bash
./watch_csi_ap.sh
```

This script:
- polls `wlan0`
- checks whether the current SSID is still `CSI_TEST_AP`
- calls `connect_csi_ap.sh` again if association is lost

## Pairing Model

Pairing is one-time logical registration, not per-switch re-registration.

- FE defines `esp_num` order
- all ESP boards boot as `RX`
- user presses the BOOT button in FE order
- the button press emits `BUTTON_EVENT(mac=...)` first
- the pressed ESP reboots locally into `TX` and opens `CSI_TEST_AP`
- RPi pairs only when both `BUTTON_EVENT` and `HELLO(role=TX, mac=...)` match
- RPi immediately sends persistent `SET_ROLE -> RX` to return that board to `RX`
- if that board keeps advertising `HELLO(role=TX)`, RPi retries `SET_ROLE -> RX`
- pairing does not require `layout` in advance; `esp_num` is assigned sequentially as `1, 2, 3, ...`
- result is persisted in `/tmp/edge-gateway/esp_pairings.json`
- button-driven `RX -> TX` is temporary and must not be stored in NVS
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

1. Flash each ESP with the same firmware image; physical identity is derived from the board MAC.
2. Ensure all boards start from default `RX`.
3. On RPi, connect `wlan0` to `CSI_TEST_AP`.
4. Start the `watch_csi_ap.sh` loop.
5. Start `edge-gateway`.
6. Publish `home-assignment` through MQTT. `layout` is optional for pairing itself.
7. Perform one-time pairing through BOOT button order.
8. Run FIRE / RESCUE / BASELINE flows.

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
