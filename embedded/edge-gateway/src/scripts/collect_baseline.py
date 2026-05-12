"""
Offline baseline collector with checkpoint-safe writes.

Collects CSI frames from UDP port 5001 in an empty room, then:
  1. Publishes mean_amplitude + environmental_modes to MQTT
  2. Saves raw CSIFrame JSONL for AI training
  3. Optionally saves partial baseline checkpoints during collection
"""

import argparse
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import paho.mqtt.client as mqtt
from core.config import MQTT_BROKER, MQTT_PATH, MQTT_PORT, MQTT_USE_TLS

_HT20_NULL = {0, 1, 2, 3, 32, 61, 62, 63}
_HT20_ACTIVE = np.array([i for i in range(64) if i not in _HT20_NULL])
CSI_PORT = 5001


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _parse_iq(raw_csi: list) -> tuple[np.ndarray, np.ndarray]:
    iq = np.array(raw_csi, dtype=np.float32)
    if len(iq) > 128:
        iq = iq[:128]
    i_values = iq[0::2]
    q_values = iq[1::2]
    amplitude = np.sqrt(i_values ** 2 + q_values ** 2)
    phase = np.arctan2(q_values, i_values)
    return amplitude, phase


def _amplitude_56(amplitude64: np.ndarray) -> np.ndarray:
    return amplitude64[_HT20_ACTIVE]


def collect(duration_s: int, building_id: str, home_id: str) -> tuple[dict, list]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", CSI_PORT))
    sock.settimeout(1.0)

    buffers: dict[tuple, list] = defaultdict(list)
    ai_frames: list[dict] = []
    seq_counter: dict[str, int] = defaultdict(int)

    deadline = time.time() + duration_s
    total = 0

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

        tx = frame.get("tx_node_id")
        rx = frame.get("rx_node_id")
        csi = frame.get("raw_csi")
        if tx is None or rx is None or not csi:
            continue

        amp64, phase64 = _parse_iq(csi)
        amp56 = _amplitude_56(amp64)
        if len(amp56) != 56:
            continue

        buffers[(tx, rx)].append(amp56)

        seq_key = f"{tx}-{rx}"
        seq_counter[seq_key] += 1
        ai_frames.append(
            {
                "schema_version": "1.0.0",
                "building_id": building_id,
                "household_id": home_id,
                "node_id": str(rx),
                "link_id": f"node_{tx}_to_node_{rx}",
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
        )

        total += 1
        if total % 100 == 0:
            remaining = int(deadline - time.time())
            print(f"  {total} frames collected, {remaining}s remaining")

    sock.close()
    print(f"[collect] done - {total} frames across {len(buffers)} links")
    return buffers, ai_frames


def compute_baseline(buffers: dict[tuple, list], baseline_version: int = 1) -> dict:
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


def save_ai_frames(ai_frames: list[dict], path: str) -> None:
    out = Path(path)
    payload = "".join(json.dumps(frame) + "\n" for frame in ai_frames)
    _atomic_write_text(out, payload)
    print(f"[ai-export] {len(ai_frames)} CSIFrames -> {out}")


def save_baseline_json(baseline: dict, path: str) -> None:
    out = Path(path)
    _atomic_write_text(out, json.dumps(baseline, indent=2))
    print(f"[baseline] saved -> {out}")


def save_partial_checkpoint(
    buffers: dict[tuple, list],
    ai_frames: list[dict],
    baseline_version: int,
    ai_out_path: str,
    baseline_out_path: str | None,
) -> None:
    if not buffers:
        return
    print("[checkpoint] saving partial baseline/frames")
    baseline = compute_baseline(buffers, baseline_version=baseline_version)
    save_ai_frames(ai_frames, ai_out_path)
    if baseline_out_path:
        save_baseline_json(baseline, baseline_out_path)


def publish_baseline(home_id: str, baseline: dict) -> None:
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
                f"-> hereo/{home_id}/control/baseline"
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


def _reconnect_wlan(
    ssid: str = "CSI_TEST_AP",
    password: str = "12345678",
    iface: str = "wlan0",
) -> None:
    print(f"[wlan] reconnecting {iface} -> {ssid}")
    _wait_for_ap(ssid, timeout_s=60)

    result = subprocess.run(
        ["nmcli", "device", "wifi", "connect", ssid, "password", password, "ifname", iface],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        hint = result.stderr.strip() or result.stdout.strip()
        print(f"[wlan] nmcli hint: {hint}")

    for _ in range(40):
        time.sleep(1)
        ip = _get_iface_ip(iface)
        if ip and ip.startswith("192.168.4."):
            print(f"[wlan] connected: {iface} -> {ip}")
            return
    print("[wlan] warning: 192.168.4.x address not observed")


def send_switch_role(tx_id: int, rx_ids: list[int], packet_count: int, interval_ms: int) -> None:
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


def _parse_tx_config(raw: str) -> tuple[int, list[int]]:
    tx_str, rx_str = raw.split(":")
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
    print(f"\n--- round {round_num}/{total_rounds} tx={tx_id} rx={rx_ids} ---")
    send_switch_role(tx_id, rx_ids, packet_count, interval_ms=50)

    if delay_s > 0:
        print(f"[wait] {delay_s}s for AP switch/reconnect")
        for remaining in range(delay_s, 0, -1):
            print(f"  {remaining}s", end="\r", flush=True)
            time.sleep(1)
        print()

    _reconnect_wlan()

    print("[sync] resending SWITCH_ROLE after reconnect")
    send_switch_role(tx_id, rx_ids, packet_count, interval_ms=50)
    time.sleep(2)

    return collect(duration_s, building_id, home_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline CSI baseline collector")
    parser.add_argument("--home-id", required=True, help="e.g. HOME-TEST-0101")
    parser.add_argument("--building-id", default="BLDG-001", help="e.g. BLDG-001")
    parser.add_argument("--duration", type=int, default=60, help="per-round collection seconds")
    parser.add_argument("--version", type=int, default=1, help="baseline_version")
    parser.add_argument("--out", default="baseline_frames.jsonl", help="AI CSIFrame JSONL output path")
    parser.add_argument(
        "--baseline-out",
        default=None,
        help="baseline JSON output path for local backup/checkpoint",
    )
    parser.add_argument("--dry-run", action="store_true", help="print baseline JSON instead of MQTT publish")
    parser.add_argument("--delay", type=int, default=30, help="wait seconds after SWITCH_ROLE")
    parser.add_argument("--tx-id", type=int, default=1, help="TX node id for single-round collection")
    parser.add_argument("--rx-ids", default="2,3", help="comma-separated RX ids")
    parser.add_argument(
        "--tx-sequence",
        nargs="+",
        metavar="TX:RX1,RX2",
        help="multi-round TX sequence, e.g. --tx-sequence 1:2,3 2:1,3 3:1,2",
    )
    args = parser.parse_args()

    if args.tx_sequence:
        sequence = [_parse_tx_config(item) for item in args.tx_sequence]
    else:
        sequence = [(args.tx_id, [int(x) for x in args.rx_ids.split(",")])]

    packet_count = args.duration * 1000 // 50 + 100

    all_buffers: dict[tuple, list] = defaultdict(list)
    all_ai_frames: list[dict] = []
    failed_rounds: list[int] = []
    interrupted = False

    try:
        for round_num, (tx_id, rx_ids) in enumerate(sequence, start=1):
            buffers, ai_frames = _collect_round(
                tx_id,
                rx_ids,
                args.duration,
                args.building_id,
                args.home_id,
                args.delay,
                packet_count,
                round_num=round_num,
                total_rounds=len(sequence),
            )
            if not buffers:
                print(f"[warn] round {round_num} (tx={tx_id}) produced no frames")
                failed_rounds.append(round_num)
                continue

            for link, frames in buffers.items():
                all_buffers[link].extend(frames)
            all_ai_frames.extend(ai_frames)

            save_partial_checkpoint(
                all_buffers,
                all_ai_frames,
                args.version,
                args.out,
                args.baseline_out,
            )
    except KeyboardInterrupt:
        interrupted = True
        print("\n[interrupt] baseline collection interrupted")
    finally:
        if interrupted and all_buffers:
            save_partial_checkpoint(
                all_buffers,
                all_ai_frames,
                args.version,
                args.out,
                args.baseline_out,
            )

    print(
        f"\n[summary] rounds={len(sequence)} ok={len(sequence) - len(failed_rounds)} failed={len(failed_rounds)}"
    )

    if not all_buffers:
        print("[error] no CSI frames collected across any round")
        sys.exit(1)

    print("[compute] building baseline")
    baseline = compute_baseline(all_buffers, baseline_version=args.version)
    save_ai_frames(all_ai_frames, args.out)

    if args.baseline_out:
        save_baseline_json(baseline, args.baseline_out)

    if args.dry_run:
        print("[dry-run] baseline JSON:")
        print(json.dumps(baseline, indent=2))
    else:
        publish_baseline(args.home_id, baseline)
        print("[done] baseline published")


if __name__ == "__main__":
    main()
