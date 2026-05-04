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
    OcrRequestMessage,
    RadarReading,
    ocr_request_to_floorplan,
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
    OcrResultMessage,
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
    # BE OCR contract (Task 5-11)
    "OcrRequestMessage",
    "OcrResultMessage",
    "ocr_request_to_floorplan",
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
    # M2 호흡 감지 목업 생성기 re-export (F401 fix while here, pre-existing debt)
    "generate_dataset",
    "generate_breathing",
    "generate_no_breathing",
    "frames_to_numpy",
]

# M2 호흡 감지 목업 생성기
from .mock_breathing import (
    generate_dataset,
    generate_breathing,
    generate_no_breathing,
    frames_to_numpy,
)
