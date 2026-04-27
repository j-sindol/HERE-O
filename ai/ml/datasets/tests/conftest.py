"""Test fixtures for ml/datasets/ schema validation."""

from __future__ import annotations

import pytest

from ml.datasets.schema_input import (
    CSIFrame,
    FloorplanRequest,
    FTMReading,
    GasSensorReading,
    InferenceRequest,
    LayoutConstraint,
    LayoutRecommendationRequest,
    ModuleHeartbeat,
    RadarReading,
)
from ml.datasets.schema_output import (
    BlockHeatmap,
    BreathingResult,
    DoorSegment,
    FloorplanPolygon,
    FloorplanResult,
    InferenceBundle,
    InferenceError,
    LayoutRecommendation,
    LocationResult,
    NodeRecommendation,
    OccupancyResult,
    RoomPolygon,
    ScenarioPhase,
    WallSegment,
    WindowSegment,
)


@pytest.fixture
def csi_frame() -> CSIFrame:
    return CSIFrame(
        building_id="bld_001",
        household_id="hh_001",
        node_id=1,
        link_id="link_1_to_2",
        timestamp_ms=1_700_000_000_000,
        sequence_number=1,
        subcarrier_count=64,
        amplitude=[1.0] * 64,
        phase=[0.0] * 64,
        channel=6,
        rssi_dbm=-55,
    )


@pytest.fixture
def heartbeat() -> ModuleHeartbeat:
    return ModuleHeartbeat(
        building_id="bld_001",
        household_id="hh_001",
        node_id=1,
        timestamp_ms=1_700_000_000_000,
        status="alive",
        battery_pct=87.5,
        rssi_dbm=-55,
        packet_loss_rate=0.02,
    )


@pytest.fixture
def gas_reading() -> GasSensorReading:
    return GasSensorReading(
        building_id="bld_001",
        household_id="hh_001",
        node_id=2,
        timestamp_ms=1_700_000_000_000,
        gas_ppm=120.0,
        smoke_density=0.05,
    )


@pytest.fixture
def floorplan_req() -> FloorplanRequest:
    return FloorplanRequest(
        request_id="req_floorplan_001",
        building_id="bld_001",
        floor_number=3,
        image_s3_url="https://s3.example.com/bld_001/floor3.png?signed=...",
        image_format="png",
    )


@pytest.fixture
def layout_constraint() -> LayoutConstraint:
    return LayoutConstraint(
        must_include_rooms=["living_room"],
        exclude_rooms=["bathroom"],
        prefer_ceiling=True,
        min_distance_m=2.0,
    )


@pytest.fixture
def layout_req(layout_constraint) -> LayoutRecommendationRequest:
    return LayoutRecommendationRequest(
        request_id="req_layout_001",
        building_id="bld_001",
        floor_number=3,
        polygon_json={"rooms": [{"id": "living_room", "vertices": [[0, 0], [10, 0], [10, 8], [0, 8]]}]},
        n_nodes=4,
        constraint=layout_constraint,
    )


@pytest.fixture
def ftm_reading() -> FTMReading:
    return FTMReading(
        building_id="bld_001",
        household_id="hh_001",
        node_pair=("node_a", "node_b"),
        timestamp_ms=1_700_000_000_000,
        distance_m=4.2,
        distance_std_m=0.3,
        rtt_ns=14_000,
        measurement_count=8,
        confidence=0.92,
    )


@pytest.fixture
def radar_reading() -> RadarReading:
    return RadarReading(
        building_id="bld_001",
        household_id="hh_001",
        node_id=3,
        timestamp_ms=1_700_000_000_000,
        presence_detected=True,
        motion_detected=False,
        distance_cm=180.5,
        energy_static=2300,
        energy_motion=120,
    )


@pytest.fixture
def inference_req(csi_frame, gas_reading) -> InferenceRequest:
    return InferenceRequest(
        request_id="req_infer_001",
        building_id="bld_001",
        household_id="hh_001",
        mode="normal",
        window_start_ms=1_700_000_000_000,
        window_end_ms=1_700_000_005_000,
        frames=[csi_frame],
        gas_readings=[gas_reading],
    )


# ===== 출력 DTO fixtures (schema_output.py) =====

@pytest.fixture
def occupancy_result() -> OccupancyResult:
    return OccupancyResult(
        request_id="req_infer_001",
        building_id="bld_001",
        household_id="hh_001",
        timestamp_ms=1_700_000_000_000,
        verdict="present",
        confidence=0.92,
        motion_state="active",
        motion_confidence=0.88,
        estimated_count_bucket="1+",
        model_version="M1_v1_robust_gaussian",
        inference_latency_ms=4.2,
        evidence={"residual_score": 1.85, "drift_level": "stable"},
    )


@pytest.fixture
def breathing_result() -> BreathingResult:
    return BreathingResult(
        request_id="req_infer_001",
        building_id="bld_001",
        household_id="hh_001",
        timestamp_ms=1_700_000_000_000,
        breathing_detected=True,
        confidence=0.78,
        estimated_bpm=16.5,
        spectral_peak_hz=0.275,
        model_version="M2_v1_fft_rule",
        inference_latency_ms=8.1,
    )


@pytest.fixture
def block_heatmap() -> BlockHeatmap:
    # 3x3x1 grid = 9 blocks
    return BlockHeatmap(
        grid_shape=(3, 3, 1),
        probabilities=[0.1, 0.2, 0.0, 0.7, 0.5, 0.0, 0.1, 0.0, 0.0],
        block_size_m=(1.0, 1.0, 2.4),
    )


@pytest.fixture
def location_result_l1() -> LocationResult:
    """L1 (room only) — MVP 기본."""
    return LocationResult(
        request_id="req_infer_001",
        building_id="bld_001",
        household_id="hh_001",
        timestamp_ms=1_700_000_000_000,
        predicted_room_id="bedroom_1",
        confidence=0.71,
        room_probabilities={
            "living_room": 0.18,
            "bedroom_1": 0.71,
            "kitchen": 0.11,
        },
        granularity_level="room",
        model_version="M3_v1_lightgbm",
        inference_latency_ms=6.0,
    )


@pytest.fixture
def location_result_l3(block_heatmap) -> LocationResult:
    """L3 (block 단위) — Stretch."""
    return LocationResult(
        request_id="req_infer_001",
        building_id="bld_001",
        household_id="hh_001",
        timestamp_ms=1_700_000_000_000,
        predicted_room_id="bedroom_1",
        confidence=0.71,
        room_probabilities={"bedroom_1": 0.71, "living_room": 0.29},
        granularity_level="block",
        block_heatmap=block_heatmap,
        model_version="M3_v1_lightgbm",
        inference_latency_ms=7.5,
    )


@pytest.fixture
def scenario_phase() -> ScenarioPhase:
    return ScenarioPhase(
        request_id="req_infer_001",
        building_id="bld_001",
        timestamp_ms=1_700_000_000_000,
        phase="warm",
        confidence=1.0,
        triggered_by=["gas_threshold", "csi_delta"],
        gas_ppm=350.0,
        elapsed_sec=120,
        csi_delta=0.45,
    )


@pytest.fixture
def inference_bundle(
    occupancy_result, breathing_result, location_result_l1, scenario_phase
) -> InferenceBundle:
    return InferenceBundle(
        request_id="req_infer_001",
        building_id="bld_001",
        household_id="hh_001",
        timestamp_ms=1_700_000_000_000,
        mode="warm",
        occupancy=occupancy_result,
        breathing=breathing_result,
        location=location_result_l1,
        phase=scenario_phase,
        integrated_verdict="not_clear",
        integrated_confidence=0.85,
        total_latency_ms=18.3,
        pipeline_version="ai_v1.0.0",
    )


@pytest.fixture
def node_recommendation() -> NodeRecommendation:
    return NodeRecommendation(
        rank=1,
        position_m=(2.5, 3.0, 2.4),
        room_id="living_room",
        mount_surface="ceiling_corner",
        total_score=0.87,
        score_breakdown={
            "coverage": 0.85,
            "link_div": 0.72,
            "survival": 0.95,
            "zsep": 0.80,
        },
        reasoning_kr="거실 북동쪽 천장 코너 — 침실·주방 모두 시야 확보",
    )


@pytest.fixture
def layout_recommendation(node_recommendation) -> LayoutRecommendation:
    second = NodeRecommendation(
        rank=2,
        position_m=(5.0, 1.5, 2.4),
        room_id="bedroom_1",
        mount_surface="wall_corner",
        total_score=0.81,
        score_breakdown={
            "coverage": 0.80,
            "link_div": 0.75,
            "survival": 0.90,
            "zsep": 0.78,
        },
        reasoning_kr="침실 남서쪽 벽 코너 — 거실 1번과 직접 링크",
    )
    return LayoutRecommendation(
        request_id="req_layout_001",
        building_id="bld_001",
        floor_number=3,
        n_nodes_requested=2,
        recommendations=[node_recommendation, second],
        overall_score=0.84,
        overall_score_breakdown={"coverage": 0.82, "link_div": 0.74},
        algorithm_used="rule_based",
        processing_time_sec=0.85,
    )


@pytest.fixture
def wall_segment() -> WallSegment:
    return WallSegment(
        id="wall_001",
        start=(0.0, 0.0),
        end=(5.0, 0.0),
        thickness_m=0.2,
    )


@pytest.fixture
def door_segment() -> DoorSegment:
    return DoorSegment(
        id="door_001",
        position=(2.5, 0.0),
        width_m=0.9,
        rotation_deg=0.0,
        connects_rooms=["living_room", "bedroom_1"],
    )


@pytest.fixture
def window_segment() -> WindowSegment:
    return WindowSegment(
        id="window_001",
        position=(1.0, 0.0),
        width_m=1.2,
        rotation_deg=0.0,
        in_wall_id="wall_001",
    )


@pytest.fixture
def room_polygon() -> RoomPolygon:
    return RoomPolygon(
        id="living_room",
        name_kr="거실",
        vertices=[(0.0, 0.0), (5.0, 0.0), (5.0, 4.0), (0.0, 4.0)],
        area_sqm=20.0,
        height_m=2.4,
    )


@pytest.fixture
def floorplan_polygon(
    room_polygon, wall_segment, door_segment, window_segment
) -> FloorplanPolygon:
    return FloorplanPolygon(
        building_id="bld_001",
        floor_number=3,
        scale_factor=0.01,  # 100px = 1m
        rooms=[room_polygon],
        walls=[wall_segment],
        doors=[door_segment],
        windows=[window_segment],
        esp_node_positions={"node_1": (2.5, 2.0)},
    )


@pytest.fixture
def floorplan_result(floorplan_polygon) -> FloorplanResult:
    return FloorplanResult(
        request_id="req_floorplan_001",
        building_id="bld_001",
        floor_number=3,
        polygon_json=floorplan_polygon,
        model_version="M4_v1_segmentation",
        processing_time_sec=3.5,
        confidence=0.91,
        warnings=[],
        success=True,
    )


@pytest.fixture
def inference_error() -> InferenceError:
    return InferenceError(
        request_id="req_infer_001",
        timestamp_ms=1_700_000_000_000,
        error_code="TIMEOUT",
        error_message="M2 inference exceeded 30ms p99 budget",
    )
