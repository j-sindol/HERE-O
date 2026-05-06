"""M2 서빙 엔드포인트 테스트.

실행 방법:
    cd ai
    pytest serve/tests/test_m2_serve.py -v
"""

from __future__ import annotations

# UDP 바인딩 비활성화 (테스트 환경에서 포트 충돌 방지)
import os
os.environ.setdefault("UDP_ENABLED", "false")

import json
import math
import socket

import numpy as np
import pytest
from fastapi.testclient import TestClient

from serve.m2_serve import (
    BUFFER_SIZE,
    _iso_to_ms,
    _mac_to_node_id,
    _parse_raw_csi,
    app,
)

client = TestClient(app)

_SC = 64       # 서브캐리어 수 (LSTMDetector input_size=128 = amp64 + phase64)
_N = 300       # 필요 프레임 수


# ---------- 헬퍼 ----------

def _make_frame(i: int) -> dict:
    """재현 가능한 mock CSIFrame dict."""
    rng = np.random.default_rng(i)
    return {
        "schema_version": "1.0.0",
        "building_id": "B001",
        "household_id": "H001",
        "node_id": 1,
        "link_id": "L001",
        "timestamp_ms": 1_000_000 + i * 100,
        "sequence_number": i,
        "subcarrier_count": _SC,
        "amplitude": rng.uniform(0.5, 1.5, _SC).tolist(),
        "phase": rng.uniform(-math.pi, math.pi, _SC).tolist(),
        "channel": 6,
        "rssi_dbm": -60,
        "antenna_index": 0,
        "bandwidth_mhz": 20,
    }


def _make_udp_payload(tx_mac: str, rx_mac: str, seq: int, n_sc: int = _SC) -> bytes:
    """mock UDP CSI uplink payload (device-device-spec §1.8)."""
    rng = np.random.default_rng(seq)
    iq = []
    for _ in range(n_sc):
        iq.extend([int(v) for v in rng.integers(-100, 100, 2)])
    payload = {
        "tx_mac": tx_mac,
        "rx_mac": rx_mac,
        "device_serial": "",
        "sequence": seq,
        "rssi": -55,
        "timestamp": "2026-05-06T00:00:00.000Z",
        "raw_csi": iq,
    }
    return json.dumps(payload).encode("utf-8")


# ---------- /m2/health ----------

def test_health_status_ok():
    assert client.get("/m2/health").status_code == 200


def test_health_fields():
    data = client.get("/m2/health").json()
    assert data["status"] == "ok"
    assert "model" in data
    assert "device" in data


def test_health_device_is_cpu():
    assert client.get("/m2/health").json()["device"] == "cpu"


# ---------- /m2/predict ----------

@pytest.fixture(scope="module")
def predict_resp():
    frames = [_make_frame(i) for i in range(_N)]
    return client.post("/m2/predict", json={"frames": frames})


def test_predict_status_ok(predict_resp):
    assert predict_resp.status_code == 200


def test_predict_breathing_detected_is_bool(predict_resp):
    assert isinstance(predict_resp.json()["breathing_detected"], bool)


def test_predict_confidence_in_range(predict_resp):
    conf = predict_resp.json()["confidence"]
    assert 0.0 <= conf <= 1.0


def test_predict_required_fields(predict_resp):
    data = predict_resp.json()
    for field in ("request_id", "building_id", "household_id",
                  "timestamp_ms", "model_version", "inference_latency_ms"):
        assert field in data, f"필드 누락: {field}"


def test_predict_latency_non_negative(predict_resp):
    assert predict_resp.json()["inference_latency_ms"] >= 0.0


def test_predict_building_household_propagated(predict_resp):
    data = predict_resp.json()
    assert data["building_id"] == "B001"
    assert data["household_id"] == "H001"


def test_predict_optional_bpm_type(predict_resp):
    bpm = predict_resp.json().get("estimated_bpm")
    if bpm is not None:
        assert isinstance(bpm, (int, float)) and bpm >= 0.0


def test_predict_optional_spectral_hz_type(predict_resp):
    hz = predict_resp.json().get("spectral_peak_hz")
    if hz is not None:
        assert isinstance(hz, (int, float)) and hz >= 0.0


# ---------- 입력 유효성 ----------

def test_predict_too_few_frames_returns_422():
    resp = client.post("/m2/predict", json={"frames": [_make_frame(i) for i in range(10)]})
    assert resp.status_code == 422


def test_predict_too_many_frames_returns_422():
    resp = client.post("/m2/predict", json={"frames": [_make_frame(i) for i in range(301)]})
    assert resp.status_code == 422


def test_predict_empty_body_returns_422():
    assert client.post("/m2/predict", json={}).status_code == 422


# ---------- _parse_raw_csi 단위 테스트 ----------

def test_parse_raw_csi_amplitude():
    # [3, 4] → amplitude = sqrt(9+16) = 5.0
    amp, _ = _parse_raw_csi([3, 4])
    assert abs(amp[0] - 5.0) < 1e-9


def test_parse_raw_csi_phase():
    # [1, 0] → phase = atan2(0, 1) = 0.0
    _, phase = _parse_raw_csi([1, 0])
    assert abs(phase[0] - 0.0) < 1e-9


def test_parse_raw_csi_null_subcarrier():
    # (0, 0) → null: amplitude=0, phase=0
    amp, phase = _parse_raw_csi([0, 0])
    assert amp[0] == 0.0
    assert phase[0] == 0.0


def test_parse_raw_csi_length():
    raw = list(range(128))  # 64쌍 = 64 서브캐리어
    amp, phase = _parse_raw_csi(raw)
    assert len(amp) == 64
    assert len(phase) == 64


# ---------- _mac_to_node_id 단위 테스트 ----------

def test_mac_to_node_id_deterministic():
    mac = "1c:db:d4:9d:91:5c"
    assert _mac_to_node_id(mac) == _mac_to_node_id(mac)


def test_mac_to_node_id_different_macs():
    assert _mac_to_node_id("aa:bb:cc:dd:ee:ff") != _mac_to_node_id("aa:bb:cc:dd:11:22")


def test_mac_to_node_id_invalid_returns_0():
    assert _mac_to_node_id("invalid") == 0


# ---------- _iso_to_ms 단위 테스트 ----------

def test_iso_to_ms_known_value():
    # 2026-01-01T00:00:00.000Z → 1767225600000
    ms = _iso_to_ms("2026-01-01T00:00:00.000Z")
    assert ms == 1_767_225_600_000


def test_iso_to_ms_fallback_on_invalid():
    before = int(__import__("time").time() * 1000)
    ms = _iso_to_ms("not-a-timestamp")
    after = int(__import__("time").time() * 1000)
    assert before <= ms <= after


# ---------- UDP 수신기 통합 테스트 ----------

def test_udp_single_packet_buffered():
    """UDP 패킷 1개 → 해당 링크 버퍼에 프레임 1개 추가."""
    from serve.m2_serve import CsiUdpProtocol, _link_buffers

    import asyncio
    loop = asyncio.new_event_loop()
    proto = CsiUdpProtocol(loop)
    loop.close()

    tx, rx = "aa:bb:cc:dd:00:01", "aa:bb:cc:dd:00:02"
    _link_buffers[(tx, rx)].clear()

    data = _make_udp_payload(tx, rx, seq=0)
    proto.datagram_received(data, ("127.0.0.1", 5001))

    assert len(_link_buffers[(tx, rx)]) == 1


def test_udp_device_serial_mismatch_dropped(monkeypatch):
    """device_serial 불일치 패킷은 폐기된다 (§1.8)."""
    import serve.m2_serve as m
    monkeypatch.setattr(m, "DEVICE_SERIAL", "rpi-mac-aa:bb:cc:dd:ee:ff")

    from serve.m2_serve import CsiUdpProtocol, _link_buffers

    import asyncio
    loop = asyncio.new_event_loop()
    proto = CsiUdpProtocol(loop)
    loop.close()

    tx, rx = "aa:bb:cc:dd:00:03", "aa:bb:cc:dd:00:04"
    _link_buffers[(tx, rx)].clear()

    payload = json.dumps({
        "tx_mac": tx, "rx_mac": rx,
        "device_serial": "rpi-mac-other",  # 불일치
        "sequence": 0, "rssi": -50,
        "timestamp": "2026-05-06T00:00:00.000Z",
        "raw_csi": [3, 4] * _SC,
    }).encode()
    proto.datagram_received(payload, ("127.0.0.1", 5001))

    assert len(_link_buffers[(tx, rx)]) == 0


def test_udp_malformed_json_ignored():
    """비정상 JSON은 무시되고 예외가 발생하지 않는다."""
    from serve.m2_serve import CsiUdpProtocol
    import asyncio
    loop = asyncio.new_event_loop()
    proto = CsiUdpProtocol(loop)
    loop.close()
    proto.datagram_received(b"not-json{{{", ("127.0.0.1", 5001))  # 예외 없어야 함


def test_udp_buffer_size_constant():
    assert BUFFER_SIZE == 300
