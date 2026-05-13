"""
Baseline WebSocket E2E 테스트 — collection_artifacts 포함
실행: python tests/baseline_ws_test.py
"""
import asyncio
import json
import time
import websockets

WS_URL = "ws://localhost:8080/ws/baseline/HOME-11-0101"
N_FRAMES = 30
SUBCARRIERS = 56

def make_frame(seq: int) -> dict:
    iq = list(range(-28, 28)) * 2  # 112개 I/Q 값
    return {
        "type": "csi_frame",
        "esp_num": 1,
        "sequence": seq,
        "freq_mhz": 2412,
        "rssi": -50,
        "noise_floor": -90,
        "iq": iq,
        "timestamp": "2026-05-13T10:30:00.000Z",
    }

COLLECTION_ARTIFACTS = {
    "type": "collection_artifacts",
    "artifact_format": "hereo_collection_artifacts_v1",
    "generated_at": "2026-05-13T10:30:35.000Z",
    "home_id": "HOME-11-0101",
    "room_id": "HOME-11-0101",
    "date_key": "20260513",
    "events": [
        {"event_type": "occupancy_label", "label": 0, "timestamp_ms": 1747130400000, "memo": "vacant"},
        {"event_type": "occupancy_label", "label": 1, "timestamp_ms": 1747130410000, "memo": "person entered"},
        {"event_type": "occupancy_label", "label": 0, "timestamp_ms": 1747130425000, "memo": "person exited"},
    ],
    "labeled_events": [
        {"event_type": "occupancy_label", "label": 0, "timestamp_ms": 1747130400000, "matched_frame_seq": 10},
        {"event_type": "occupancy_label", "label": 1, "timestamp_ms": 1747130410000, "matched_frame_seq": 210},
    ],
    "run_meta": {
        "scenario": "M1 occupancy basic",
        "n_nodes": 3,
        "n_subcarriers": 56,
        "sampling_rate_hz": 20.0,
        "duration_s": 30,
    },
    "match_summary": {
        "event_count": 3,
        "raw_frame_count": N_FRAMES,
        "labeled_event_count": 2,
        "match_window_ms": 3000,
        "within_window_count": 2,
        "delta_min_ms": 72,
        "delta_p50_ms": 2394,
        "delta_p95_ms": 5000,
        "delta_max_ms": 6000,
    },
}


async def run():
    print(f"[TEST] Connecting to {WS_URL}")
    async with websockets.connect(WS_URL) as ws:
        # 1. session_start
        await ws.send(json.dumps({
            "type": "session_start",
            "home_id": "HOME-11-0101",
            "trigger": "MANUAL_RECALIBRATION",
            "n_nodes": 3,
            "n_antennas": 1,
            "n_subcarriers": SUBCARRIERS,
            "expected_frames": N_FRAMES,
            "sampling_rate_hz": 20.0,
            "started_at": "2026-05-13T10:30:00.000Z",
        }))
        print("[TEST] session_start sent")

        ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        print(f"[TEST] session_ack: {ack}")
        assert ack["type"] == "session_ack", f"expected session_ack, got {ack}"

        # 2. csi_frames
        for i in range(1, N_FRAMES + 1):
            await ws.send(json.dumps(make_frame(i)))
        print(f"[TEST] {N_FRAMES} csi_frames sent")

        # 3. collection_artifacts (NEW)
        await ws.send(json.dumps(COLLECTION_ARTIFACTS))
        print("[TEST] collection_artifacts sent")

        # 4. session_end
        await ws.send(json.dumps({
            "type": "session_end",
            "home_id": "HOME-11-0101",
            "total_frames_sent": N_FRAMES,
            "ended_at": "2026-05-13T10:30:35.000Z",
        }))
        print("[TEST] session_end sent")

        # 5. session_closed 수신
        closed = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
        print(f"[TEST] session_closed: {json.dumps(closed, indent=2)}")
        assert closed["type"] == "session_closed"
        print(f"\n✅ SUCCESS")
        print(f"  received_frames: {closed.get('received_frames')}")
        print(f"  s3_raw_csi_key:  {closed.get('s3_raw_csi_key')}")
        print(f"  s3_events_key:   {closed.get('s3_events_key')}")
        print(f"  s3_labeled_events_key: {closed.get('s3_labeled_events_key')}")
        print(f"  s3_run_meta_key: {closed.get('s3_run_meta_key')}")


if __name__ == "__main__":
    asyncio.run(run())
