"""msgpack 직렬화 라운드트립 테스트.

DoD: model_dump → msgpack.packb → msgpack.unpackb → model_validate → 원본과 동등.
용도: BE↔ai/ MQ payload (RabbitMQ) 직렬화 (spec §1-2).
"""

from __future__ import annotations

import msgpack
import pytest
from pydantic import BaseModel

from ml.datasets.schema_input import (
    CSIFrame,
    FloorplanRequest,
    FTMReading,
    GasSensorReading,
    InferenceRequest,
    LayoutRecommendationRequest,
    ModuleHeartbeat,
    RadarReading,
    SyncSignal,
)


def _roundtrip(model: BaseModel) -> BaseModel:
    """model → dump(dict) → msgpack bytes → unpacked dict → validate(model)."""
    cls = type(model)
    packed = msgpack.packb(model.model_dump(mode="python"), use_bin_type=True)
    assert isinstance(packed, bytes) and len(packed) > 0
    unpacked = msgpack.unpackb(packed, raw=False)
    return cls.model_validate(unpacked)


@pytest.mark.parametrize(
    "fixture_name",
    [
        "csi_frame",
        "heartbeat",
        "sync_signal",
        "gas_reading",
        "floorplan_req",
        "layout_req",
        "ftm_reading",
        "radar_reading",
        "inference_req",
    ],
)
def test_msgpack_roundtrip_equality(fixture_name, request):
    """모든 DTO에 대해 round-trip 후 model_dump 동등성."""
    original = request.getfixturevalue(fixture_name)
    restored = _roundtrip(original)
    assert restored.model_dump() == original.model_dump()


def test_csi_frame_roundtrip_preserves_subcarrier_lists(csi_frame):
    restored = _roundtrip(csi_frame)
    assert restored.amplitude == csi_frame.amplitude
    assert restored.phase == csi_frame.phase
    assert restored.subcarrier_count == csi_frame.subcarrier_count


def test_ftm_node_pair_tuple_coercion_after_msgpack(ftm_reading):
    """msgpack은 tuple → list로 직렬화. Pydantic v2는 list → tuple로 강제 변환."""
    restored = _roundtrip(ftm_reading)
    assert isinstance(restored.node_pair, tuple)
    assert restored.node_pair == ftm_reading.node_pair


def test_inference_request_nested_frames_roundtrip(inference_req):
    """InferenceRequest의 nested CSIFrame 리스트 보존."""
    restored = _roundtrip(inference_req)
    assert len(restored.frames) == len(inference_req.frames)
    assert restored.frames[0].link_id == inference_req.frames[0].link_id
    assert restored.gas_readings[0].gas_ppm == inference_req.gas_readings[0].gas_ppm


def test_optional_none_fields_preserved(heartbeat):
    """battery_pct=None 등 Optional[None] 필드가 round-trip 후에도 None."""
    minimal_hb = ModuleHeartbeat(
        building_id="bld",
        household_id="hh",
        node_id="n",
        timestamp_ms=1,
        status="dead",
    )
    restored = _roundtrip(minimal_hb)
    assert restored.battery_pct is None
    assert restored.rssi_dbm is None
    assert restored.packet_loss_rate is None
