"""
Offline baseline collector.

Collects CSI frames from UDP port 5001, then:
  1. Publishes mean_amplitude + environmental_modes to MQTT
  2. Saves raw CSIFrame JSONL for AI training data

This script supports both payload styles:
  - gateway-v2 style: tx_node_id / rx_node_id
  - current sending branch style: tx_mac / rx_mac, resolved via saved pairing
"""

import argparse
import json
import socket
import ssl
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import paho.mqtt.client as mqtt
from core.config import MQTT_BROKER, MQTT_PATH, MQTT_PORT, MQTT_USE_TLS
from core.store import load_home_id, load_pairing

# For inference engine: HT20 active 56 subcarriers
_HT20_NULL = {0, 1, 2, 3, 32, 61, 62, 63}
_HT20_ACTIVE = np.array([i for i in range(64) if i not in _HT20_NULL])

CSI_PORT = 5001


def _parse_iq(raw_csi: list) -> tuple[np.ndarray, np.ndarray]:
    """Return (amplitude[64], phase[64]) from raw I/Q bytes."""
    iq = np.array(raw_csi, dtype=np.float32)
    if len(iq) > 128:
        iq = iq[:128]
    i_vals = iq[0::2]
    q_vals = iq[1::2]
    amplitude = np.sqrt(i_vals ** 2 + q_vals ** 2)
    phase = np.arctan2(q_vals, i_vals)
    return amplitude, phase


def _amplitude_56(amplitude64: np.ndarray) -> np.ndarray:
    return amplitude64[_HT20_ACTIVE]


def _normalize_mac(mac: str | None) -> str | None:
    if not isinstance(mac, str):
        return None
    mac = mac.strip().upper()
    return mac or None


def _load_node_mapping(home_id: str) -> dict[str, int]:
    return {
        _normalize_mac(mac): esp_num
        for esp_num, mac in load_pairing(home_id).items()
        if _normalize_mac(mac)
    }


def _resolve_link(frame: dict, mac_to_node_id: dict[str, int]) -> tuple[int | None, int | None]:
    tx = frame.get("tx_node_id")
    rx = frame.get("rx_node_id")
    if tx is not None and rx is not None:
        try:
            return int(tx), int(rx)
        except (TypeError, ValueError):
            return None, None

    tx_mac = _normalize_mac(frame.get("tx_mac"))
    rx_mac = _normalize_mac(frame.get("rx_mac"))
    if not tx_mac or not rx_mac:
        return None, None
    return mac_to_node_id.get(tx_mac), mac_to_node_id.get(rx_mac)


def collect(duration_s: int, building_id: str, home_id: str) -> tuple[dict, list]:
    """
    Listen on UDP 5001 for duration_s seconds.

    Returns:
        buffers: {(tx, rx): [amplitude_56, ...]}
        ai_frames: [CSIFrame dict, ...]
    """
    mac_to_node_id = _load_node_mapping(home_id)
    if not mac_to_node_id:
        print(f"[warn] no saved pairing for home_id={home_id}; mac-based frames will be skipped")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", CSI_PORT))
    sock.settimeout(1.0)

    buffers: dict[tuple[int, int], list] = defaultdict(list)
    ai_frames: list[dict] = []
    seq_counter: dict[str, int] = defaultdict(int)

    deadline = time.time() + duration_s
    total = 0
    skipped_unmapped = 0

    print(f"[collect] listening on UDP {CSI_PORT} for {duration_s}s")
    while time.time() < deadline:
        try:
            data, _ = sock.recvfrom(65535)
        except socket.timeout:
            continue
        try:
            frame = json.loads(data)
        except json.JSONDecodeError:
            continue

        tx, rx = _resolve_link(frame, mac_to_node_id)
        csi = frame.get("raw_csi")
        if tx is None or rx is None or not csi:
            skipped_unmapped += 1
            continue

        amp64, phase64 = _parse_iq(csi)
        amp56 = _amplitude_56(amp64)
        if len(amp56) != 56:
            continue

        buffers[(tx, rx)].append(amp56)

        link_id = f"node_{tx}_to_node_{rx}"
        seq_key = f"{tx}-{rx}"
        seq_counter[seq_key] += 1

        ai_frame = {
            "schema_version": "1.0.0",
            "building_id": building_id,
            "household_id": home_id,
            "node_id": str(rx),
            "link_id": link_id,
            "timestamp_ms": int(time.time() * 1000),
            "sequence_number": seq_counter[seq_key],
            "subcarrier_count": 64,
            "amplitude": amp64.tolist(),
            "phase": phase64.tolist(),
            "channel": 1,
            "rssi_dbm": frame.get("rssi", 0),
            "antenna_index": 0,
            "bandwidth_mhz": 20,
        }
        ai_frames.append(ai_frame)

        total += 1
        if total % 100 == 0:
            remaining = int(deadline - time.time())
            print(f"  {total} frames collected, {remaining}s remaining")

    sock.close()
    print(
        f"[collect] done - {total} frames across {len(buffers)} links"
        f" (skipped_unmapped={skipped_unmapped})"
    )
    return buffers, ai_frames


def compute_baseline(buffers: dict[tuple, list], baseline_version: int = 1) -> dict:
    """Compute mean_amplitude (56) and environmental_modes per link."""
    sorted_links = sorted(buffers.keys())
    mean_amplitude = []
    environmental_modes = []

    for link in sorted_links:
        frames = np.stack(buffers[link])
        mean = frames.mean(axis=0)
        mean_amplitude.append(mean.tolist())

        centered = frames - mean
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        environmental_modes.append(vt[0].tolist())

        print(
            f"  link tx={link[0]} rx={link[1]}: {len(frames)} frames "
            f"amp=[{mean.min():.1f}, {mean.max():.1f}]"
        )

    return {
        "baseline_version": baseline_version,
        "mean_amplitude": mean_amplitude,
        "environmental_modes": environmental_modes,
        "links": [{"tx": t, "rx": r} for t, r in sorted_links],
    }


def save_ai_frames(ai_frames: list[dict], path: str):
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fp:
        for frame in ai_frames:
            fp.write(json.dumps(frame) + "\n")
    print(f"[ai-export] {len(ai_frames)} CSIFrames -> {out}")


def publish_baseline(home_id: str, baseline: dict):
    result = [None]

    def on_connect(client, userdata, flags, rc, properties=None):
        if rc == 0:
            client.publish(
                f"hereo/{home_id}/control/baseline",
                json.dumps(baseline),
                qos=1,
                retain=True,
            )
            print(
                f"[mqtt] published baseline v{baseline['baseline_version']} "
                f"-> hereo/{home_id}/control/baseline (retain)"
            )
            result[0] = True
        else:
            print(f"[mqtt] connect failed rc={rc}")
            result[0] = False

    client = mqtt.Client(
        client_id="baseline-collector",
        clean_session=True,
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        transport="websockets",
    )
    client.ws_set_options(path=MQTT_PATH)
    if MQTT_USE_TLS:
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
    client.on_connect = on_connect
    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=30)
    client.loop_start()

    for _ in range(50):
        if result[0] is not None:
            break
        time.sleep(0.1)

    client.loop_stop()
    client.disconnect()


def _get_iface_ip(iface: str) -> str | None:
    try:
        out = subprocess.run(
            ["ip", "addr", "show", iface],
            capture_output=True,
            text=True,
        ).stdout
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("inet "):
                return line.split()[1].split("/")[0]
    except Exception:
        pass
    return None


def _wait_for_ap(ssid: str, timeout_s: int = 60) -> bool:
    print(f"[wlan] waiting for AP '{ssid}'")
    for i in range(timeout_s):
        out = subprocess.run(
            ["nmcli", "-t", "-f", "SSID", "device", "wifi", "list", "--rescan", "yes"],
            capture_output=True,
            text=True,
        ).stdout
        if ssid in out:
            print(f"[wlan] AP found ({i + 1}s)")
            return True
        time.sleep(1)
    print(f"[wlan] AP '{ssid}' not found within {timeout_s}s")
    return False


def _reconnect_wlan(ssid: str = "CSI_TEST_AP", password: str = "12345678", iface: str = "wlan0"):
    print(f"[wlan] reconnecting {iface} -> {ssid}")
    _wait_for_ap(ssid, timeout_s=60)

    result = subprocess.run(
        ["nmcli", "device", "wifi", "connect", ssid, "password", password, "ifname", iface],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        hint = result.stderr.strip() or result.stdout.strip()
        print(f"[wlan] nmcli hint: {hint} (waiting for NetworkManager autoconnect)")

    for _ in range(40):
        time.sleep(1)
        ip = _get_iface_ip(iface)
        if ip and ip.startswith("192.168.4."):
            print(f"[wlan] connected: {iface} -> {ip}")
            return
    print("[wlan] warning: failed to confirm 192.168.4.x IP, continuing anyway")


def send_switch_role(tx_id: int, rx_ids: list[int], packet_count: int, interval_ms: int):
    """Broadcast SWITCH_ROLE command to all ESP32 nodes."""
    msg = json.dumps(
        {
            "cmd": "SWITCH_ROLE",
            "current_tx": tx_id,
            "current_rx": rx_ids,
            "packet_count": packet_count,
            "interval_ms": interval_ms,
            "guard_time_ms": 0,
            "server_time_ms": int(time.time() * 1000),
        }
    ).encode()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.sendto(msg, ("192.168.4.255", 5002))
        print(f"[switch_role] tx={tx_id} rx={rx_ids} -> 192.168.4.255:5002")
    except OSError as exc:
        print(f"[switch_role] send failed: {exc}")
    finally:
        sock.close()


def _parse_tx_config(text: str) -> tuple[int, list[int]]:
    """'3:1,2' -> (3, [1, 2])."""
    tx_str, rx_str = text.split(":")
    return int(tx_str), [int(x) for x in rx_str.split(",")]


def _collect_round(
    tx_id: int,
    rx_ids: list[int],
    duration_s: int,
    building_id: str,
    home_id: str,
    delay_s: int,
    packet_count: int,
    round_num: int,
    total_rounds: int,
) -> tuple[dict, list]:
    """SWITCH_ROLE -> wait -> reconnect -> resend sync -> collect."""
    print(f"\n--- round {round_num}/{total_rounds} tx={tx_id} rx={rx_ids} ---")

    send_switch_role(tx_id, rx_ids, packet_count, interval_ms=50)

    if delay_s > 0:
        print(f"[wait] {delay_s}s for AP handoff and reconnect")
        for i in range(delay_s, 0, -1):
            print(f"  {i}s", end="\r", flush=True)
            time.sleep(1)
        print()

    _reconnect_wlan()

    print("[sync] resending sync after reboot")
    send_switch_role(tx_id, rx_ids, packet_count, interval_ms=50)
    time.sleep(2)

    return collect(duration_s, building_id, home_id)


def _resolve_default_home_id() -> str | None:
    return load_home_id()


def main():
    parser = argparse.ArgumentParser(description="Offline CSI baseline collector")
    parser.add_argument("--home-id", default=None, help="for example HOME-TEST-0101")
    parser.add_argument("--building-id", default="BLDG-001", help="for example BLDG-001")
    parser.add_argument("--duration", type=int, default=60, help="collection time per round in seconds")
    parser.add_argument("--version", type=int, default=1, help="baseline_version")
    parser.add_argument(
        "--out",
        default="baseline_frames.jsonl",
        help="AI export JSONL path",
    )
    parser.add_argument(
        "--baseline-out",
        default=None,
        help="optional baseline JSON output path",
    )
    parser.add_argument("--dry-run", action="store_true", help="skip MQTT publish")
    parser.add_argument("--delay", type=int, default=30, help="wait after SWITCH_ROLE in seconds")
    parser.add_argument("--tx-id", type=int, default=1, help="TX node ID for single round")
    parser.add_argument("--rx-ids", default="2,3", help="RX node IDs for single round")
    parser.add_argument(
        "--tx-sequence",
        nargs="+",
        metavar="TX:RX1,RX2",
        help="for example: --tx-sequence 1:2,3 2:1,3 3:1,2",
    )
    args = parser.parse_args()

    home_id = args.home_id or _resolve_default_home_id()
    if not home_id:
        print("[error] home_id is required; pass --home-id or store one in the gateway first")
        sys.exit(1)

    if args.tx_sequence:
        sequence = [_parse_tx_config(text) for text in args.tx_sequence]
    else:
        sequence = [(args.tx_id, [int(x) for x in args.rx_ids.split(",")])]

    packet_count = args.duration * 1000 // 50 + 100

    all_buffers: dict[tuple, list] = defaultdict(list)
    all_ai_frames: list[dict] = []
    failed_rounds: list[int] = []

    for i, (tx_id, rx_ids) in enumerate(sequence, start=1):
        buffers, ai_frames = _collect_round(
            tx_id,
            rx_ids,
            args.duration,
            args.building_id,
            home_id,
            args.delay,
            packet_count,
            round_num=i,
            total_rounds=len(sequence),
        )
        if not buffers:
            print(f"[warn] round {i} (tx={tx_id}) had no data")
            failed_rounds.append(i)
            continue
        for link, frames in buffers.items():
            all_buffers[link].extend(frames)
        all_ai_frames.extend(ai_frames)

    print(
        f"\n--- finished {len(sequence)} rounds "
        f"(success={len(sequence) - len(failed_rounds)}, failed={len(failed_rounds)}) ---"
    )

    if not all_buffers:
        print("[error] no CSI data collected")
        sys.exit(1)

    print("[compute] building baseline")
    baseline = compute_baseline(all_buffers, baseline_version=args.version)

    save_ai_frames(all_ai_frames, args.out)

    if args.baseline_out:
        out = Path(args.baseline_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
        print(f"[baseline] saved -> {out}")

    if args.dry_run:
        print("[dry-run] baseline JSON:")
        print(json.dumps(baseline, indent=2))
    else:
        publish_baseline(home_id, baseline)
        print("[done] complete")


if __name__ == "__main__":
    main()
