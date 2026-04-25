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
    SyncSignal,
)


@pytest.fixture
def csi_frame() -> CSIFrame:
    return CSIFrame(
        building_id="bld_001",
        household_id="hh_001",
        node_id="node_a",
        link_id="node_a_to_node_b",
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
        node_id="node_a",
        timestamp_ms=1_700_000_000_000,
        status="alive",
        battery_pct=87.5,
        rssi_dbm=-55,
        packet_loss_rate=0.02,
    )


@pytest.fixture
def sync_signal() -> SyncSignal:
    return SyncSignal(
        building_id="bld_001",
        household_id="hh_001",
        sync_master_node_id="node_a",
        timestamp_ms=1_700_000_000_000,
        epoch_id=42,
        slot_us=1000,
        drift_ms=0.15,
    )


@pytest.fixture
def gas_reading() -> GasSensorReading:
    return GasSensorReading(
        building_id="bld_001",
        household_id="hh_001",
        node_id="node_gas_1",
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
        node_id="node_radar_1",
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
