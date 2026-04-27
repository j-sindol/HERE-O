"""Pydantic v2 validation tests for output DTOs.

DoD: 필드 유효성 / Literal 검증 / granularity_level 4단계 / 직렬화 round-trip.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ml.datasets.schema_output import (
    BlockHeatmap,
    BreathingResult,
    DoorSegment,
    FloorplanPolygon,
    InferenceBundle,
    InferenceError,
    LayoutRecommendation,
    LocationResult,
    NodeRecommendation,
    OccupancyResult,
    RoomPolygon,
    ScenarioPhase,
)


# ---------- schema_version 일관성 ----------

class TestSchemaVersion:
    def test_default_is_semver_1_0_0(
        self,
        occupancy_result,
        breathing_result,
        location_result_l1,
        scenario_phase,
        inference_bundle,
        layout_recommendation,
        floorplan_result,
        floorplan_polygon,
        inference_error,
    ):
        for dto in (
            occupancy_result,
            breathing_result,
            location_result_l1,
            scenario_phase,
            inference_bundle,
            layout_recommendation,
            floorplan_result,
            floorplan_polygon,
            inference_error,
        ):
            assert dto.schema_version == "1.0.0"

    def test_extra_field_forbidden(self, occupancy_result):
        data = occupancy_result.model_dump()
        data["unknown_field"] = "x"
        with pytest.raises(ValidationError):
            OccupancyResult.model_validate(data)


# ---------- OccupancyResult (M1) ----------

class TestOccupancyResult:
    def test_verdict_literal(self, occupancy_result):
        data = occupancy_result.model_dump()
        data["verdict"] = "panic"
        with pytest.raises(ValidationError):
            OccupancyResult.model_validate(data)

    def test_confidence_range(self, occupancy_result):
        data = occupancy_result.model_dump()
        data["confidence"] = 1.5
        with pytest.raises(ValidationError):
            OccupancyResult.model_validate(data)

    def test_motion_state_optional(self):
        # motion_state 없는 case 허용
        result = OccupancyResult(
            request_id="r",
            building_id="b",
            household_id="h",
            timestamp_ms=1,
            verdict="absent",
            confidence=0.95,
            model_version="M1_v1",
            inference_latency_ms=3.0,
        )
        assert result.motion_state is None
        assert result.motion_confidence is None

    def test_count_bucket_default_unknown(self):
        result = OccupancyResult(
            request_id="r",
            building_id="b",
            household_id="h",
            timestamp_ms=1,
            verdict="present",
            confidence=0.9,
            model_version="M1_v1",
            inference_latency_ms=4.0,
        )
        assert result.estimated_count_bucket == "unknown"

    def test_inference_latency_must_be_non_negative(self, occupancy_result):
        data = occupancy_result.model_dump()
        data["inference_latency_ms"] = -1.0
        with pytest.raises(ValidationError):
            OccupancyResult.model_validate(data)


# ---------- BreathingResult (M2) ----------

class TestBreathingResult:
    def test_confidence_range(self, breathing_result):
        data = breathing_result.model_dump()
        data["confidence"] = -0.1
        with pytest.raises(ValidationError):
            BreathingResult.model_validate(data)

    def test_optional_bpm_can_be_none(self):
        result = BreathingResult(
            request_id="r",
            building_id="b",
            household_id="h",
            timestamp_ms=1,
            breathing_detected=False,
            confidence=0.5,
            model_version="M2_v1",
            inference_latency_ms=10.0,
        )
        assert result.estimated_bpm is None
        assert result.spectral_peak_hz is None


# ---------- BlockHeatmap ----------

class TestBlockHeatmap:
    def test_probabilities_length_must_match_grid(self):
        with pytest.raises(ValidationError) as exc_info:
            BlockHeatmap(
                grid_shape=(3, 3, 1),  # expect 9
                probabilities=[0.1] * 8,  # got 8
            )
        assert "probabilities length" in str(exc_info.value)

    def test_probabilities_must_be_in_unit_interval(self):
        with pytest.raises(ValidationError) as exc_info:
            BlockHeatmap(
                grid_shape=(2, 2, 1),
                probabilities=[0.1, 0.2, 1.5, 0.3],  # 1.5 invalid
            )
        assert "[0, 1]" in str(exc_info.value)

    def test_block_size_optional(self):
        heatmap = BlockHeatmap(
            grid_shape=(2, 2, 1),
            probabilities=[0.25, 0.25, 0.25, 0.25],
        )
        assert heatmap.block_size_m is None

    def test_zero_dimension_grid_rejected(self):
        # rows=0 → 의미 없는 heatmap, expected length가 0이어도 거부
        with pytest.raises(ValidationError) as exc_info:
            BlockHeatmap(grid_shape=(0, 3, 1), probabilities=[])
        assert "dimensions must all be > 0" in str(exc_info.value)

    def test_negative_dimension_rejected(self):
        with pytest.raises(ValidationError) as exc_info:
            BlockHeatmap(grid_shape=(2, -1, 1), probabilities=[])
        assert "dimensions must all be > 0" in str(exc_info.value)


# ---------- LocationResult (M3) — 4 granularity levels ----------

class TestLocationResult:
    def test_granularity_level_room_default(self, location_result_l1):
        assert location_result_l1.granularity_level == "room"
        assert location_result_l1.block_heatmap is None
        assert location_result_l1.estimated_position_m is None

    def test_granularity_level_block_requires_heatmap(self, location_result_l1):
        data = location_result_l1.model_dump()
        data["granularity_level"] = "block"
        # block_heatmap 미채움 → 거부
        with pytest.raises(ValidationError) as exc_info:
            LocationResult.model_validate(data)
        assert "block_heatmap" in str(exc_info.value)

    def test_granularity_level_block_with_heatmap_ok(self, location_result_l3):
        assert location_result_l3.granularity_level == "block"
        assert location_result_l3.block_heatmap is not None

    def test_granularity_level_meter_requires_position(self, location_result_l1):
        data = location_result_l1.model_dump()
        data["granularity_level"] = "meter"
        # estimated_position_m 미채움 → 거부
        with pytest.raises(ValidationError) as exc_info:
            LocationResult.model_validate(data)
        assert "estimated_position_m" in str(exc_info.value)

    def test_granularity_level_invalid_literal(self, location_result_l1):
        data = location_result_l1.model_dump()
        data["granularity_level"] = "city"
        with pytest.raises(ValidationError):
            LocationResult.model_validate(data)

    def test_predicted_room_must_be_in_probabilities(self, location_result_l1):
        data = location_result_l1.model_dump()
        data["predicted_room_id"] = "garage"  # not in keys
        with pytest.raises(ValidationError) as exc_info:
            LocationResult.model_validate(data)
        assert "not in room_probabilities" in str(exc_info.value)

    def test_room_probability_value_range(self, location_result_l1):
        data = location_result_l1.model_dump()
        data["room_probabilities"] = {"bedroom_1": 1.5, "living_room": 0.2}
        with pytest.raises(ValidationError) as exc_info:
            LocationResult.model_validate(data)
        assert "not in [0, 1]" in str(exc_info.value)

    def test_meter_level_with_position_ok(self):
        result = LocationResult(
            request_id="r",
            building_id="b",
            household_id="h",
            timestamp_ms=1,
            predicted_room_id="bedroom_1",
            confidence=0.7,
            room_probabilities={"bedroom_1": 0.7, "living_room": 0.3},
            granularity_level="meter",
            estimated_position_m=(2.5, 1.8),
            position_confidence=0.6,
            position_radius_m=0.5,
            model_version="M3_v1",
            inference_latency_ms=8.0,
        )
        assert result.granularity_level == "meter"


# ---------- ScenarioPhase (M5) ----------

class TestScenarioPhase:
    def test_phase_literal(self, scenario_phase):
        data = scenario_phase.model_dump()
        data["phase"] = "hot"
        with pytest.raises(ValidationError):
            ScenarioPhase.model_validate(data)

    def test_triggered_by_literal(self, scenario_phase):
        data = scenario_phase.model_dump()
        data["triggered_by"] = ["unknown_trigger"]
        with pytest.raises(ValidationError):
            ScenarioPhase.model_validate(data)


# ---------- InferenceBundle ----------

class TestInferenceBundle:
    def test_mode_literal(self, inference_bundle):
        data = inference_bundle.model_dump()
        data["mode"] = "panic"
        with pytest.raises(ValidationError):
            InferenceBundle.model_validate(data)

    def test_integrated_verdict_literal(self, inference_bundle):
        data = inference_bundle.model_dump()
        data["integrated_verdict"] = "yes"
        with pytest.raises(ValidationError):
            InferenceBundle.model_validate(data)

    def test_all_model_results_optional(self):
        # 평시: occupancy만 채우는 경우
        bundle = InferenceBundle(
            request_id="r",
            building_id="b",
            household_id="h",
            timestamp_ms=1,
            mode="normal",
            integrated_verdict="clear",
            integrated_confidence=0.8,
            total_latency_ms=5.0,
            pipeline_version="ai_v1",
        )
        assert bundle.occupancy is None
        assert bundle.breathing is None
        assert bundle.location is None
        assert bundle.phase is None


# ---------- LayoutRecommendation (M6) ----------

class TestLayoutRecommendation:
    def test_recommendations_count_matches_n_requested(self, layout_recommendation):
        data = layout_recommendation.model_dump()
        data["n_nodes_requested"] = 3  # but recommendations has 2
        with pytest.raises(ValidationError) as exc_info:
            LayoutRecommendation.model_validate(data)
        assert "recommendations length" in str(exc_info.value)

    def test_rank_must_be_consecutive_from_1(self, node_recommendation):
        # rank=1, rank=3 (gap) → 거부
        bad_second = NodeRecommendation(
            rank=3,
            position_m=(5.0, 1.5, 2.4),
            room_id="bedroom_1",
            mount_surface="wall_corner",
            total_score=0.81,
            score_breakdown={"coverage": 0.80},
            reasoning_kr="x",
        )
        with pytest.raises(ValidationError) as exc_info:
            LayoutRecommendation(
                request_id="r",
                building_id="b",
                floor_number=1,
                n_nodes_requested=2,
                recommendations=[node_recommendation, bad_second],
                overall_score=0.8,
                overall_score_breakdown={},
                algorithm_used="rule_based",
                processing_time_sec=0.5,
            )
        assert "rank must be" in str(exc_info.value)

    def test_mount_surface_literal(self, node_recommendation):
        data = node_recommendation.model_dump()
        data["mount_surface"] = "floor"  # invalid
        with pytest.raises(ValidationError):
            NodeRecommendation.model_validate(data)

    def test_alternatives_default_empty(self, layout_recommendation):
        assert layout_recommendation.alternatives == []


# ---------- InferenceError ----------

class TestInferenceError:
    def test_error_code_literal(self, inference_error):
        data = inference_error.model_dump()
        data["error_code"] = "OOPS"
        with pytest.raises(ValidationError):
            InferenceError.model_validate(data)

    def test_partial_bundle_optional(self, inference_error):
        assert inference_error.partial_bundle is None


# ---------- Polygon.json sub-schemas (§4) ----------

class TestPolygonSchemas:
    def test_door_must_connect_exactly_two_rooms(self):
        with pytest.raises(ValidationError) as exc_info:
            DoorSegment(
                id="door_x",
                position=(1.0, 0.0),
                width_m=0.9,
                rotation_deg=0.0,
                connects_rooms=["living_room"],  # only 1
            )
        assert "exactly 2 room_ids" in str(exc_info.value)

    def test_room_polygon_min_3_vertices(self):
        with pytest.raises(ValidationError) as exc_info:
            RoomPolygon(
                id="r",
                vertices=[(0.0, 0.0), (1.0, 0.0)],  # only 2
                area_sqm=1.0,
            )
        assert "≥ 3 points" in str(exc_info.value)

    def test_floorplan_polygon_unit_meter_only(self, floorplan_polygon):
        data = floorplan_polygon.model_dump()
        data["unit"] = "feet"
        with pytest.raises(ValidationError):
            FloorplanPolygon.model_validate(data)

    def test_scale_factor_must_be_positive(self, floorplan_polygon):
        data = floorplan_polygon.model_dump()
        data["scale_factor"] = 0.0
        with pytest.raises(ValidationError):
            FloorplanPolygon.model_validate(data)


# ---------- FloorplanResult.polygon_json 강타입 검증 ----------

class TestFloorplanResultPolygonStrict:
    """FloorplanResult.polygon_json은 FloorplanPolygon 스키마 준수 필수.
    임의 dict 거부 — 잘못된 room/wall/door/window payload 차단.
    """

    def test_polygon_json_invalid_shape_rejected(self, floorplan_result):
        from ml.datasets.schema_output import FloorplanResult
        data = floorplan_result.model_dump()
        # 필수 필드(rooms/walls/doors/windows/scale_factor) 누락 시 거부
        data["polygon_json"] = {"unit": "meter"}
        with pytest.raises(ValidationError):
            FloorplanResult.model_validate(data)

    def test_polygon_json_invalid_door_rejected(self, floorplan_result):
        """polygon_json 내부 DoorSegment의 connects_rooms 위반도 차단."""
        from ml.datasets.schema_output import FloorplanResult
        data = floorplan_result.model_dump()
        data["polygon_json"]["doors"][0]["connects_rooms"] = ["only_one"]
        with pytest.raises(ValidationError):
            FloorplanResult.model_validate(data)
