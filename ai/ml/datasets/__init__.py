"""HERE:O AI datasets 모듈 — DTO·Mock 생성기·라벨 도구.

Task 2-1 ~ 2-5 구현 위치.
"""

from .schema_input import (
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
from .schema_output import (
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

__all__ = [
    # Input DTOs (Task 2-1)
    "CSIFrame",
    "ModuleHeartbeat",
    "GasSensorReading",
    "FloorplanRequest",
    "LayoutConstraint",
    "LayoutRecommendationRequest",
    "FTMReading",
    "RadarReading",
    "InferenceRequest",
    # Output DTOs (Task 2-2)
    "OccupancyResult",
    "BreathingResult",
    "BlockHeatmap",
    "LocationResult",
    "ScenarioPhase",
    "InferenceBundle",
    "NodeRecommendation",
    "LayoutRecommendation",
    "FloorplanResult",
    "InferenceError",
    "WallSegment",
    "DoorSegment",
    "WindowSegment",
    "RoomPolygon",
    "FloorplanPolygon",
]
