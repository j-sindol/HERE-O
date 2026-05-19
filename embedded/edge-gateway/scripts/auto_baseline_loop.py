#!/usr/bin/env python3
"""Run repeated baseline collection requests or station/AP watchdog checks.

This script is intentionally conservative:
- It only counts registered occupancy ESP MACs from esp_pairings.json.
- It only publishes BASELINE_LEARNING when the local collection UI reports IDLE.
- In watchdog mode it does not publish MQTT and only restarts AP on clear zero-station failure.
- It does not kill the gateway process.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Iterable

import paho.mqtt.client as mqtt


BROKER = "k14a206.p.ssafy.io"
PORT = 443
WS_PATH = "/mqtt"
DEFAULT_STATUS_URL = "http://127.0.0.1:8765/api/status"
DEFAULT_HOME_ID = "HOME-206-0104"
DEFAULT_PAIRING_FILE = Path("/home/pi/.local/state/edge-gateway/esp_pairings.json")
DEFAULT_START_AP_SCRIPT = Path("scripts/start_ap.sh")

_stop = False
_log_file: Path | None = None


def _handle_stop(signum: int, frame: object) -> None:
    del signum, frame
    global _stop
    _stop = True


def log(message: str) -> None:
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {message}"
    print(line, flush=True)
    if _log_file is not None:
        _log_file.parent.mkdir(parents=True, exist_ok=True)
        with _log_file.open("a", encoding="utf-8") as fp:
            fp.write(line + "\n")


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def int_env(values: dict[str, str], key: str, default: int) -> int:
    try:
        return int(float(values.get(key, str(default))))
    except ValueError:
        return default


def bool_env(values: dict[str, str], key: str, default: bool = False) -> bool:
    raw = values.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def normalize_mac(mac: str) -> str:
    return mac.strip().upper()


def load_registered_macs(pairing_file: Path, home_id: str) -> set[str]:
    if not pairing_file.exists():
        log(f"WARN pairing file not found: {pairing_file}; station count will include all stations")
        return set()
    data = json.loads(pairing_file.read_text())
    home = data.get("homes", {}).get(home_id, {})
    items = home.get("mac_mappings", [])
    macs = {normalize_mac(item["mac"]) for item in items if item.get("mac")}
    if not macs:
        log(f"WARN no registered MACs found for {home_id}; station count will include all stations")
    return macs


def parse_station_dump(output: str) -> set[str]:
    macs: set[str] = set()
    for line in output.splitlines():
        if line.startswith("Station "):
            parts = line.split()
            if len(parts) >= 2:
                macs.add(normalize_mac(parts[1]))
    return macs


def run_station_dump() -> set[str] | None:
    commands: list[list[str]]
    if os.geteuid() == 0:
        commands = [["iw", "dev", "wlan0", "station", "dump"]]
    else:
        commands = [
            ["iw", "dev", "wlan0", "station", "dump"],
            ["sudo", "-n", "iw", "dev", "wlan0", "station", "dump"],
        ]
    last_error = ""
    for command in commands:
        result = subprocess.run(command, text=True, capture_output=True, check=False)
        if result.returncode == 0:
            return parse_station_dump(result.stdout)
        last_error = (result.stderr or result.stdout or "").strip()
    log(f"WARN station dump failed: {last_error or 'unknown error'}")
    return None


def restart_ap(start_ap_script: Path, settle_s: int, reason: str) -> bool:
    script = start_ap_script
    if not script.is_absolute():
        script = Path.cwd() / script
    if not script.exists():
        log(f"WARN AP restart skipped: script not found: {script}")
        return False
    log(f"AP restart requested: reason={reason} script={script}")
    command = [str(script)] if os.geteuid() == 0 else ["sudo", "-n", str(script)]
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.stdout.strip():
        for line in result.stdout.strip().splitlines()[-20:]:
            log(f"AP restart stdout: {line}")
    if result.stderr.strip():
        for line in result.stderr.strip().splitlines()[-20:]:
            log(f"AP restart stderr: {line}")
    if result.returncode != 0:
        log(f"WARN AP restart failed: rc={result.returncode}")
        return False
    log(f"AP restart complete; waiting {settle_s}s for ESP association")
    time.sleep(settle_s)
    return True


def get_status(status_url: str) -> dict[str, object] | None:
    try:
        with urllib.request.urlopen(status_url, timeout=3) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        log(f"WARN status check failed: {exc}")
        return None


def publish_baseline(home_id: str) -> bool:
    topic = f"hereo/{home_id}/control/system"
    payload = json.dumps(
        {
            "command": "START_SCAN",
            "mode": "BASELINE_LEARNING",
            "trigger": "AUTO_BASELINE_LOOP",
            "source": "edge_auto_baseline_loop",
        }
    )
    published = False

    def on_connect(client: mqtt.Client, userdata: object, flags: object, reason_code: object, properties: object) -> None:
        del userdata, flags, properties
        log(f"MQTT connected rc={reason_code}; publishing {topic} {payload}")
        client.publish(topic, payload, qos=1)

    def on_publish(client: mqtt.Client, userdata: object, mid: int, reason_code: object, properties: object) -> None:
        del client, userdata, mid, properties
        nonlocal published
        log(f"MQTT PUBACK rc={reason_code}")
        published = True

    client = mqtt.Client(
        client_id=f"edge-rpi-auto-baseline-{os.getpid()}-{int(time.time())}",
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        transport="websockets",
    )
    client.ws_set_options(path=WS_PATH)
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
    client.on_connect = on_connect
    client.on_publish = on_publish
    client.connect(BROKER, PORT, keepalive=30)
    client.loop_start()
    deadline = time.monotonic() + 10
    try:
        while time.monotonic() < deadline and not published and not _stop:
            time.sleep(0.1)
    finally:
        client.loop_stop()
        client.disconnect()
    return published


def wait_while_collecting(
    status_url: str,
    poll_s: int,
    registered: set[str],
    min_stations: int,
    start_ap_script: Path,
    ap_settle_s: int,
    enable_ap_restart: bool,
) -> None:
    zero_station_polls = 0
    ap_restarted = False
    while not _stop:
        status = get_status(status_url)
        mode = str(status.get("mode")) if status else "UNKNOWN"
        raw = status.get("raw", {}) if status else {}
        raw_live = raw.get("is_live") if isinstance(raw, dict) else None
        if mode == "IDLE":
            log(f"gateway IDLE; raw_live={raw_live}")
            return
        stations = run_station_dump()
        count = 0
        matched: list[str] = []
        missing: list[str] = []
        if stations is not None:
            count, matched, missing = summarize_stations(stations, registered)
        if count == 0:
            zero_station_polls += 1
        else:
            zero_station_polls = 0
        log(f"collection running or gateway busy: mode={mode} raw_live={raw_live}")
        if (
            enable_ap_restart
            and not ap_restarted
            and mode == "BASELINE_LEARNING"
            and raw_live is not True
            and zero_station_polls >= 2
        ):
            log(
                "baseline appears stuck before CSI: "
                f"stations={count}/{min_stations} matched={matched} missing={missing}"
            )
            ap_restarted = restart_ap(
                start_ap_script,
                ap_settle_s,
                reason="baseline_stuck_zero_station",
            )
            zero_station_polls = 0
        time.sleep(poll_s)


def summarize_stations(stations: set[str], registered: set[str]) -> tuple[int, list[str], list[str]]:
    if not registered:
        return len(stations), sorted(stations), []
    matched = sorted(stations & registered)
    missing = sorted(registered - stations)
    return len(matched), matched, missing


def run_watch_only(
    status_url: str,
    poll_s: int,
    registered: set[str],
    min_stations: int,
    start_ap_script: Path,
    ap_settle_s: int,
    stale_station_polls: int,
    stale_raw_polls: int,
    ap_restart_cooldown_s: int,
    enable_ap_restart: bool,
    once: bool,
) -> int:
    low_station_polls = 0
    no_raw_polls = 0
    last_ap_restart_at = 0.0
    log(
        "station watchdog started: "
        f"min_stations={min_stations} poll_s={poll_s} "
        f"ap_restart={'on' if enable_ap_restart else 'off'}"
    )
    while not _stop:
        status = get_status(status_url)
        mode = str(status.get("mode")) if status else "UNKNOWN"
        raw = status.get("raw", {}) if status else {}
        raw_live = raw.get("is_live") if isinstance(raw, dict) else None

        stations = run_station_dump()
        if stations is None:
            log(f"watch: mode={mode} raw_live={raw_live} station_dump=failed")
            if once:
                return 2
            time.sleep(poll_s)
            continue

        count, matched, missing = summarize_stations(stations, registered)
        if count == 0:
            low_station_polls += 1
        elif count < min_stations and (mode == "IDLE" or raw_live is not True):
            low_station_polls += 1
        else:
            low_station_polls = 0

        if mode == "BASELINE_LEARNING" and raw_live is not True:
            no_raw_polls += 1
        else:
            no_raw_polls = 0

        log(
            f"watch: mode={mode} raw_live={raw_live} "
            f"stations={count}/{min_stations} matched={matched} missing={missing} "
            f"low_station_polls={low_station_polls} no_raw_polls={no_raw_polls}"
        )

        restart_allowed_for_mode = mode == "IDLE" or (
            mode == "BASELINE_LEARNING" and raw_live is not True
        )
        restart_cooldown_ok = time.monotonic() - last_ap_restart_at >= ap_restart_cooldown_s
        restart_reason = None
        if restart_allowed_for_mode and low_station_polls >= stale_station_polls:
            restart_reason = f"watch_{mode.lower()}_low_station_{count}_of_{min_stations}_{low_station_polls}_polls"
        elif mode == "BASELINE_LEARNING" and no_raw_polls >= stale_raw_polls:
            restart_reason = f"watch_baseline_no_raw_{no_raw_polls}_polls"

        if (
            enable_ap_restart
            and restart_reason
            and restart_cooldown_ok
        ):
            restart_ap(
                start_ap_script,
                ap_settle_s,
                reason=restart_reason,
            )
            low_station_polls = 0
            no_raw_polls = 0
            last_ap_restart_at = time.monotonic()
        elif enable_ap_restart and restart_reason and not restart_cooldown_ok:
            log(
                "AP restart suppressed by cooldown: "
                f"reason={restart_reason} cooldown_s={ap_restart_cooldown_s}"
            )

        if once:
            return 0 if count >= min_stations else 2
        time.sleep(poll_s)

    log("station watchdog stopped")
    return 0


def main(argv: Iterable[str]) -> int:
    global _log_file
    env = load_env(Path(".env"))
    duration_s = int_env(env, "BASELINE_DURATION_S", 600)
    min_stations = int_env(env, "BASELINE_MIN_ALIVE_NODES", 7)
    relay_controlled_default = bool_env(env, "BASELINE_RELAY_CONTROLLED", False)
    default_poll_s = 30

    parser = argparse.ArgumentParser()
    parser.add_argument("--home-id", default=env.get("HOME_ID", DEFAULT_HOME_ID))
    parser.add_argument("--min-stations", type=int, default=min_stations)
    parser.add_argument("--duration-s", type=int, default=duration_s)
    parser.add_argument("--poll-s", type=int, default=default_poll_s)
    parser.add_argument("--cooldown-s", type=int, default=60)
    parser.add_argument("--status-url", default=DEFAULT_STATUS_URL)
    parser.add_argument("--pairing-file", type=Path, default=DEFAULT_PAIRING_FILE)
    parser.add_argument("--start-ap-script", type=Path, default=DEFAULT_START_AP_SCRIPT)
    parser.add_argument("--ap-settle-s", type=int, default=30)
    parser.add_argument("--stale-station-polls", type=int, default=2)
    parser.add_argument("--stale-raw-polls", type=int, default=6)
    parser.add_argument("--ap-restart-cooldown-s", type=int, default=180)
    parser.add_argument(
        "--relay-controlled",
        dest="relay_controlled",
        action="store_true",
        default=relay_controlled_default,
        help="skip pre-publish station gate because relay is OFF while IDLE; gateway will power ESPs and wait for HELLO",
    )
    parser.add_argument(
        "--no-relay-controlled",
        dest="relay_controlled",
        action="store_false",
        help="require station gate before MQTT publish",
    )
    parser.add_argument("--no-ap-restart", action="store_true", help="do not restart AP automatically")
    parser.add_argument("--dry-run", action="store_true", help="check gates without publishing MQTT")
    parser.add_argument("--watch-only", action="store_true", help="monitor station/AP state without publishing MQTT")
    parser.add_argument("--log-file", type=Path, default=None, help="append logs to this file as well as stdout")
    parser.add_argument("--once", action="store_true", help="run one gate check and exit")
    args = parser.parse_args(list(argv))
    _log_file = args.log_file

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    registered = load_registered_macs(args.pairing_file, args.home_id)
    log(
        "auto baseline loop started: "
        f"home_id={args.home_id} min_stations={args.min_stations} "
        f"duration_s={args.duration_s} relay_controlled={args.relay_controlled} "
        f"registered_count={len(registered) or 'all'}"
    )

    if args.watch_only:
        return run_watch_only(
            args.status_url,
            args.poll_s,
            registered,
            args.min_stations,
            args.start_ap_script,
            args.ap_settle_s,
            args.stale_station_polls,
            args.stale_raw_polls,
            args.ap_restart_cooldown_s,
            not args.no_ap_restart,
            args.once,
        )

    low_station_polls = 0
    while not _stop:
        status = get_status(args.status_url)
        mode = str(status.get("mode")) if status else "UNKNOWN"
        if mode != "IDLE":
            log(f"skip request: gateway mode={mode}")
            if args.once:
                return 2
            time.sleep(args.poll_s)
            continue

        if args.relay_controlled:
            low_station_polls = 0
            log(
                "relay-controlled gate: skipping pre-publish station check; "
                "gateway BASELINE_LEARNING will turn relay ON and wait for ESP HELLO"
            )
        else:
            stations = run_station_dump()
            if stations is None:
                if args.once:
                    return 2
                time.sleep(args.poll_s)
                continue
            count, matched, missing = summarize_stations(stations, registered)
            if count < args.min_stations:
                log(
                    f"skip request: stations {count}/{args.min_stations}; "
                    f"matched={matched}; missing={missing}"
                )
                low_station_polls += 1
                if (
                    not args.no_ap_restart
                    and not args.dry_run
                    and count == 0
                    and low_station_polls >= args.stale_station_polls
                ):
                    restart_ap(
                        args.start_ap_script,
                        args.ap_settle_s,
                        reason=f"idle_zero_station_{low_station_polls}_polls",
                    )
                    low_station_polls = 0
                if args.once:
                    return 2
                time.sleep(args.poll_s)
                continue

            low_station_polls = 0
            log(
                f"station gate passed: {count}/{args.min_stations}; "
                f"matched={matched}; missing_registered={missing}"
            )
        if args.dry_run:
            log("dry-run: MQTT publish skipped")
            return 0
        if publish_baseline(args.home_id):
            log("baseline request published")
            time.sleep(15)
            wait_while_collecting(
                args.status_url,
                args.poll_s,
                registered,
                args.min_stations,
                args.start_ap_script,
                args.ap_settle_s,
                not args.no_ap_restart,
            )
            if args.once:
                return 0
            if not _stop:
                log(f"cooldown {args.cooldown_s}s before next request")
                time.sleep(args.cooldown_s)
        else:
            log("WARN baseline publish did not receive PUBACK")
            time.sleep(args.poll_s)

    log("auto baseline loop stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
