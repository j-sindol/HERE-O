"""Pydantic v2 validation tests for input DTOs.

DoD: 필드 유효성 / Literal 검증 / required·optional 처리.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ml.datasets.schema_input import (
    CSIFrame,
    FloorplanRequest,
    InferenceRequest,
    LayoutRecommendationRequest,
    ModuleHeartbeat,
    RadarReading,
)


# ---------- schema_version 일관성 ----------

class TestSchemaVersion:
    def test_default_is_semver_1_0_0(self, csi_frame, heartbeat,
                                      gas_reading, floorplan_req, layout_req,
                                      ftm_reading, radar_reading, inference_req):
        for dto in (csi_frame, heartbeat, gas_reading,
                    floorplan_req, layout_req, ftm_reading, radar_reading,
                    inference_req):
            assert dto.schema_version == "1.0.0"

    def test_custom_version_accepted(self, csi_frame):
        data = csi_frame.model_dump()
        data["schema_version"] = "1.2.0"
        new = CSIFrame.model_validate(data)
        assert new.schema_version == "1.2.0"


# ---------- CSIFrame ----------

class TestCSIFrame:
    def test_valid_frame(self, csi_frame):
        assert csi_frame.subcarrier_count == 64
        assert len(csi_frame.amplitude) == 64
        assert len(csi_frame.phase) == 64

    def test_default_antenna_and_bandwidth(self, csi_frame):
        assert csi_frame.antenna_index == 0
        assert csi_frame.bandwidth_mhz == 20

    def test_subcarrier_count_must_be_positive(self, csi_frame):
        data = csi_frame.model_dump()
        data["subcarrier_count"] = 0
        with pytest.raises(ValidationError):
            CSIFrame.model_validate(data)

    def test_channel_range_2_4ghz(self, csi_frame):
        # spec §2-1: 1~13 for 2.4GHz (channel 14는 일본 전용, spec 외)
        data = csi_frame.model_dump()
        for invalid in (0, 14, 15):
            data["channel"] = invalid
            with pytest.raises(ValidationError):
                CSIFrame.model_validate(data)

    def test_amplitude_length_must_match_subcarrier_count(self, csi_frame):
        data = csi_frame.model_dump()
        data["amplitude"] = [1.0] * 32  # subcarrier_count=64인데 32개 → 거부
        with pytest.raises(ValidationError) as exc_info:
            CSIFrame.model_validate(data)
        assert "amplitude length" in str(exc_info.value)

    def test_phase_length_must_match_subcarrier_count(self, csi_frame):
        data = csi_frame.model_dump()
        data["phase"] = [0.0] * 30  # subcarrier_count=64인데 30개 → 거부
        with pytest.raises(ValidationError) as exc_info:
            CSIFrame.model_validate(data)
        assert "phase length" in str(exc_info.value)

    def test_extra_field_forbidden(self, csi_frame):
        data = csi_frame.model_dump()
        data["unknown_field"] = "x"
        with pytest.raises(ValidationError):
            CSIFrame.model_validate(data)


# ---------- ModuleHeartbeat ----------

class TestModuleHeartbeat:
    def test_status_literal_only(self, heartbeat):
        data = heartbeat.model_dump()
        data["status"] = "unknown"
        with pytest.raises(ValidationError):
            ModuleHeartbeat.model_validate(data)

    def test_battery_pct_range(self, heartbeat):
        data = heartbeat.model_dump()
        data["battery_pct"] = 150.0
        with pytest.raises(ValidationError):
            ModuleHeartbeat.model_validate(data)

    def test_optional_fields_can_be_none(self):
        hb = ModuleHeartbeat(
            building_id="bld",
            household_id="hh",
            node_id=1,
            timestamp_ms=1,
            status="degraded",
        )
        assert hb.battery_pct is None
        assert hb.packet_loss_rate is None


# ---------- FloorplanRequest ----------

class TestFloorplanRequest:
    def test_image_format_literal(self, floorplan_req):
        data = floorplan_req.model_dump()
        data["image_format"] = "bmp"
        with pytest.raises(ValidationError):
            FloorplanRequest.model_validate(data)

    def test_image_format_pdf_rejected(self, floorplan_req):
        data = floorplan_req.model_dump()
        data["image_format"] = "pdf"
        with pytest.raises(ValidationError):
            FloorplanRequest.model_validate(data)

    def test_dpi_default(self, floorplan_req):
        assert floorplan_req.target_resolution_dpi == 200

    def test_dpi_range(self, floorplan_req):
        data = floorplan_req.model_dump()
        data["target_resolution_dpi"] = 50
        with pytest.raises(ValidationError):
            FloorplanRequest.model_validate(data)


# ---------- LayoutRecommendationRequest ----------

class TestLayoutRecommendationRequest:
    def test_default_algorithm_rule_based(self, layout_req):
        assert layout_req.algorithm == "rule_based"

    def test_n_nodes_must_be_positive(self, layout_req):
        data = layout_req.model_dump()
        data["n_nodes"] = 0
        with pytest.raises(ValidationError):
            LayoutRecommendationRequest.model_validate(data)

    def test_constraint_optional(self):
        req = LayoutRecommendationRequest(
            request_id="r",
            building_id="b",
            floor_number=1,
            polygon_json={},
            n_nodes=2,
        )
        assert req.constraint is None
        assert req.algorithm == "rule_based"


# ---------- RadarReading (Stretch) ----------

class TestRadarReading:
    def test_default_mode_normal(self, radar_reading):
        assert radar_reading.mode == "normal"

    def test_mode_literal_engineering(self, radar_reading):
        data = radar_reading.model_dump()
        data["mode"] = "engineering"
        new = RadarReading.model_validate(data)
        assert new.mode == "engineering"

    def test_invalid_mode(self, radar_reading):
        data = radar_reading.model_dump()
        data["mode"] = "debug"
        with pytest.raises(ValidationError):
            RadarReading.model_validate(data)


# ---------- InferenceRequest 중첩 구조 ----------

class TestInferenceRequest:
    def test_default_requested_models(self, inference_req):
        assert inference_req.requested_models == ["m1", "m2", "m3"]

    def test_mode_literal(self, inference_req):
        data = inference_req.model_dump()
        data["mode"] = "panic"
        with pytest.raises(ValidationError):
            InferenceRequest.model_validate(data)

    def test_frames_nested_csi_frame(self, inference_req, csi_frame):
        assert len(inference_req.frames) == 1
        assert inference_req.frames[0].link_id == csi_frame.link_id

    def test_default_empty_stretch_lists(self, inference_req):
        assert inference_req.ftm_readings == []
        assert inference_req.radar_readings == []

    def test_requested_model_literal_validation(self, csi_frame):
        with pytest.raises(ValidationError):
            InferenceRequest(
                request_id="r",
                building_id="b",
                household_id="h",
                mode="normal",
                window_start_ms=0,
                window_end_ms=1,
                frames=[csi_frame],
                requested_models=["m99"],  # invalid
            )

    def test_window_start_must_be_before_or_equal_end(self, csi_frame):
        with pytest.raises(ValidationError) as exc_info:
            InferenceRequest(
                request_id="r",
                building_id="b",
                household_id="h",
                mode="normal",
                window_start_ms=2_000,
                window_end_ms=1_000,  # start > end → 거부
                frames=[csi_frame],
            )
        assert "window_start_ms" in str(exc_info.value)

    def test_frames_must_be_non_empty(self, csi_frame):
        """CSI 추론은 최소 1개 frame 필요 — frames=[]는 거부."""
        with pytest.raises(ValidationError) as exc_info:
            InferenceRequest(
                request_id="r",
                building_id="b",
                household_id="h",
                mode="normal",
                window_start_ms=0,
                window_end_ms=1,
                frames=[],
            )
        assert "frames" in str(exc_info.value)
        assert "too_short" in str(exc_info.value)

    def test_window_start_equal_end_allowed(self, csi_frame):
        # 0-duration 윈도우 (start == end)는 허용 (boundary case)
        req = InferenceRequest(
            request_id="r",
            building_id="b",
            household_id="h",
            mode="normal",
            window_start_ms=1_000,
            window_end_ms=1_000,
            frames=[csi_frame],
        )
        assert req.window_start_ms == req.window_end_ms
