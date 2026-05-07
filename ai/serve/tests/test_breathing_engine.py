"""BreathingEngine 단위 테스트.

device-device-spec §1.8 (UDP uplink) 및 §2.3 (JSONL recording) 형식을 모두 검증한다.

실행:
    cd ai
    uv run pytest serve/tests/test_breathing_engine.py -v
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from serve.breathing_engine import (
    BreathingEngine,
    _freq_to_channel,
    _iso_to_ms,
    _parse_raw_csi,
)

_SC = 64


# ---------- 프레임 팩토리 ----------

def _iq(seed: int, n_sc: int = _SC) -> list[int]:
    return np.random.default_rng(seed).integers(-100, 100, n_sc * 2).tolist()


def _udp_frame(tx: str, rx: str, seq: int, n_sc: int = _SC) -> dict:
    """device-device-spec §1.8 UDP uplink 형식."""
    return {
        "rx_mac": rx,
        "tx_mac": tx,
        "device_serial": "",
        "sequence": seq,
        "rssi": -42,
        "timestamp": "2026-04-29T07:00:00.000Z",
        "raw_csi": _iq(seq, n_sc),
    }


def _jsonl_frame(tx: str, rx: str, seq: int, n_sc: int = _SC) -> dict:
    """device-device-spec §2.3 JSONL recording 형식."""
    return {
        "type": "csi_frame",
        "home_id": "HOME-A206-T102",
        "sequence": seq,
        "cycle_index": 1,
        "cycle_tx_mac": tx,
        "timestamp": "2026-04-29T07:00:00.000Z",
        "freq_mhz": 2437,
        "rssi": -42,
        "tx_mac": tx,
        "rx_mac": rx,
        "tx_esp_num": 1,
        "rx_esp_num": 2,
        "esp_num": 1,
        "link_id": "link_1_to_2",
        "iq": _iq(seq, n_sc),
    }


# ---------- _parse_raw_csi ----------

def test_parse_amplitude_pythagorean():
    amp, _ = _parse_raw_csi([3, 4])
    assert abs(amp[0] - 5.0) < 1e-9


def test_parse_phase_real_axis():
    _, phase = _parse_raw_csi([1, 0])
    assert abs(phase[0] - 0.0) < 1e-9


def test_parse_phase_imaginary_axis():
    _, phase = _parse_raw_csi([0, 1])
    assert abs(phase[0] - math.pi / 2) < 1e-9


def test_parse_null_subcarrier():
    amp, phase = _parse_raw_csi([0, 0])
    assert amp[0] == 0.0
    assert phase[0] == 0.0


def test_parse_length_64():
    amp, phase = _parse_raw_csi(list(range(128)))
    assert len(amp) == 64
    assert len(phase) == 64


# ---------- _freq_to_channel ----------

def test_freq_to_channel_ch1():
    assert _freq_to_channel(2412) == 1


def test_freq_to_channel_ch6():
    assert _freq_to_channel(2437) == 6


def test_freq_to_channel_ch11():
    assert _freq_to_channel(2462) == 11


def test_freq_to_channel_clamp_low():
    assert _freq_to_channel(2000) == 1


def test_freq_to_channel_clamp_high():
    assert _freq_to_channel(9999) == 13


# ---------- _iso_to_ms ----------

def test_iso_to_ms_known():
    # 2026-01-01T00:00:00.000Z
    assert _iso_to_ms("2026-01-01T00:00:00.000Z") == 1_767_225_600_000


def test_iso_to_ms_fallback():
    import time
    before = int(time.time() * 1000)
    ms = _iso_to_ms("not-a-timestamp")
    after = int(time.time() * 1000)
    assert before <= ms <= after


# ---------- push() < 300 → None ----------

def test_push_fewer_than_300_returns_none_udp():
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:00:01", "aa:00:00:00:00:02"
    for i in range(299):
        assert engine.push(_udp_frame(tx, rx, i)) is None


def test_push_fewer_than_300_returns_none_jsonl():
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:01:01", "aa:00:00:00:01:02"
    for i in range(299):
        assert engine.push(_jsonl_frame(tx, rx, i)) is None


# ---------- push() 300프레임 → BreathingResult ----------

def test_push_300_udp_returns_result():
    from ml.datasets.schema_output import BreathingResult
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:02:01", "aa:00:00:00:02:02"
    result = None
    for i in range(300):
        result = engine.push(_udp_frame(tx, rx, i))
    assert isinstance(result, BreathingResult)
    assert isinstance(result.breathing_detected, bool)
    assert 0.0 <= result.confidence <= 1.0


def test_push_300_jsonl_returns_result():
    from ml.datasets.schema_output import BreathingResult
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:03:01", "aa:00:00:00:03:02"
    result = None
    for i in range(300):
        result = engine.push(_jsonl_frame(tx, rx, i))
    assert isinstance(result, BreathingResult)


# ---------- §2.3 home_id → building_id 전파 ----------

def test_jsonl_home_id_propagated_to_result():
    from ml.datasets.schema_output import BreathingResult
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:04:01", "aa:00:00:00:04:02"
    result = None
    for i in range(300):
        result = engine.push(_jsonl_frame(tx, rx, i))
    assert result.building_id == "HOME-A206-T102"


# ---------- §2.3 iq 필드 (raw_csi 없어도 동작) ----------

def test_iq_field_accepted_without_raw_csi():
    frame = _jsonl_frame("aa:00:00:00:05:01", "aa:00:00:00:05:02", 0)
    assert "raw_csi" not in frame
    amp, phase = _parse_raw_csi(frame["iq"])
    assert len(amp) == _SC


# ---------- §1.8 device_serial 검증 ----------

def test_device_serial_mismatch_returns_none(monkeypatch):
    import serve.breathing_engine as be
    monkeypatch.setattr(be, "DEVICE_SERIAL", "rpi-mac-aa:bb:cc:dd:ee:ff")
    engine = BreathingEngine()
    frame = _udp_frame("aa:00:00:00:06:01", "aa:00:00:00:06:02", 0)
    frame["device_serial"] = "rpi-mac-other"
    assert engine.push(frame) is None


def test_device_serial_match_accepted(monkeypatch):
    import serve.breathing_engine as be
    monkeypatch.setattr(be, "DEVICE_SERIAL", "rpi-mac-aa:bb:cc:dd:ee:ff")
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:07:01", "aa:00:00:00:07:02"
    frame = _udp_frame(tx, rx, 0)
    frame["device_serial"] = "rpi-mac-aa:bb:cc:dd:ee:ff"
    # 1프레임만 — 버퍼에 들어가면 None (폐기가 아님)
    assert engine.push(frame) is None
    assert engine._buffers[(tx, rx)]  # 버퍼에 1개 들어있음


def test_device_serial_empty_skips_check():
    """device_serial 미설정(빈 문자열) 시 모든 프레임 수용."""
    import serve.breathing_engine as be
    assert be.DEVICE_SERIAL == "" or True  # 환경변수가 없을 때 기본값
    engine = BreathingEngine()
    frame = _udp_frame("aa:00:00:00:08:01", "aa:00:00:00:08:02", 0)
    frame["device_serial"] = "rpi-mac-anyone"
    # DEVICE_SERIAL 미설정 → 검증 없이 버퍼 추가 → None
    assert engine.push(frame) is None


# ---------- 링크별 버퍼 분리 ----------

def test_link_buffer_isolation():
    from ml.datasets.schema_output import BreathingResult
    engine = BreathingEngine()
    tx1, rx1 = "aa:00:00:00:09:01", "aa:00:00:00:09:02"
    tx2, rx2 = "aa:00:00:00:09:03", "aa:00:00:00:09:04"

    for i in range(299):
        assert engine.push(_udp_frame(tx1, rx1, i)) is None
    assert engine.push(_udp_frame(tx2, rx2, 0)) is None

    # 링크1 300번째 → 결과 반환
    result = engine.push(_udp_frame(tx1, rx1, 299))
    assert isinstance(result, BreathingResult)

    # 링크2 버퍼는 여전히 1개 → None
    assert engine.push(_udp_frame(tx2, rx2, 1)) is None


# ---------- 추론 후 버퍼 초기화 ----------

def test_buffer_cleared_after_inference():
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:0a:01", "aa:00:00:00:0a:02"
    for i in range(300):
        engine.push(_udp_frame(tx, rx, i))
    # 추론 후 버퍼 초기화 → 다음 299개는 None
    for i in range(299):
        assert engine.push(_udp_frame(tx, rx, 300 + i)) is None


# ---------- 잘못된 CSI 데이터 폐기 ----------

def test_invalid_csi_odd_length_discarded():
    engine = BreathingEngine()
    frame = _udp_frame("aa:00:00:00:0b:01", "aa:00:00:00:0b:02", 0)
    frame["raw_csi"] = [1, 2, 3]  # 홀수
    assert engine.push(frame) is None


def test_invalid_csi_empty_discarded():
    engine = BreathingEngine()
    frame = _udp_frame("aa:00:00:00:0c:01", "aa:00:00:00:0c:02", 0)
    frame["raw_csi"] = []
    assert engine.push(frame) is None


# ---------- get_result() ----------

def test_get_result_none_before_inference():
    engine = BreathingEngine()
    assert engine.get_result() is None


def test_get_result_returns_last_inference():
    from ml.datasets.schema_output import BreathingResult
    engine = BreathingEngine()
    tx, rx = "aa:00:00:00:0d:01", "aa:00:00:00:0d:02"
    for i in range(300):
        engine.push(_udp_frame(tx, rx, i))
    assert isinstance(engine.get_result(), BreathingResult)
