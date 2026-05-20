"""HERE:O AI 출력 DTO 정의 (Pydantic v2).

Source spec: docs/02-설계/AI-접점-DTO.md §3 + §4 + §6
경계: ai/ FastAPI 추론 결과 → BE(Spring Boot) → FE(WebSocket) 출력 계약.

DTO 구성 (10 + Polygon.json 5):
  결과 DTO (10):
    - OccupancyResult                — M1 결과 (verdict + optional motion_state)
    - BreathingResult                — M2 결과 (호흡 감지)
    - BlockHeatmap                   — LocationResult sub-model (L2/L3)
    - LocationResult                 — M3 결과 (room/block/subblock/meter 4계층)
    - ScenarioPhase                  — M5 결과 (Cold/Warm)
    - InferenceBundle                — 통합 응답 (M1+M2+M3+M5 묶음)
    - NodeRecommendation             — LayoutRecommendation sub-model
    - LayoutRecommendation           — M6 결과 (추천 N개 + alternatives)
    - FloorplanResult                — M4 결과 (Polygon.json wrapper)
    - InferenceError                 — 표준 에러 응답

  Polygon.json sub-schemas (5, §4):
    - WallSegment / DoorSegment / WindowSegment
    - RoomPolygon
    - FloorplanPolygon               — M4 Polygon.json 본체 (FloorplanResult.polygon_json 채움 후보)

직렬화 정책 (spec §1-2):
  - JSON: REST API
  - msgpack: MQ payload (RabbitMQ)
  - schema_version: 모든 최상위 DTO 필수 (semver "MAJOR.MINOR.PATCH")
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ---------- 기본 설정 ----------

class _DTOBase(BaseModel):
    """모든 출력 DTO 최상위 공통 베이스.

    - extra="forbid": 정의되지 않은 필드 거부 (계약 명시성 ↑)
    - schema_version: semver 1.0.0 (spec §1-3)
    - validate_assignment: 사후 mutation 시에도 검증
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    schema_version: str = "1.0.0"


class _SubModel(BaseModel):
    """sub-model 공통 베이스 (schema_version 없음, extra forbid)."""

    model_config = ConfigDict(extra="forbid")


# ---------- 1. OccupancyResult (M1) ----------

class OccupancyResult(_DTOBase):
    """M1 재실 분류 결과 — Optional Motion State 포함."""

    request_id: str
    building_id: str
    household_id: str
    timestamp_ms: int

    # 핵심 출력 (MVP 필수)
    verdict: Literal["present", "absent", "unknown"]
    confidence: float = Field(ge=0.0, le=1.0)

    # 옵션: 움직임 3분류 (모델 정확도 ≥ 70% 시만 채움)
    motion_state: Literal["absent", "still", "active", "unknown"] | None = None
    motion_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    # 보조 (D23 holding — 정수 금지, bucket만)
    estimated_count_bucket: Literal["0", "1+", "unknown"] = "unknown"

    # 모델 메타
    model_version: str
    inference_latency_ms: float = Field(ge=0.0)

    # 근거 (Layer A/B/D/E holding — 자유 dict)
    evidence: dict | None = None


# ---------- 2. BreathingResult (M2) ----------

class BreathingResult(_DTOBase):
    """M2 호흡 감지 결과."""

    request_id: str
    building_id: str
    household_id: str
    timestamp_ms: int

    breathing_detected: bool
    confidence: float = Field(ge=0.0, le=1.0)

    # 보조 (정상 호흡: 10~30 BPM, 0.1~0.5 Hz)
    estimated_bpm: float | None = Field(default=None, ge=0.0)
    spectral_peak_hz: float | None = Field(default=None, ge=0.0)

    model_version: str
    inference_latency_ms: float = Field(ge=0.0)

    evidence: dict | None = None


# ---------- 3. LocationResult + BlockHeatmap (M3) ----------

class BlockHeatmap(_SubModel):
    """방 내 N×M×L 블록 단위 점유 확률 (L2/L3 출력)."""

    grid_shape: tuple[int, int, int]  # (rows, cols, layers)
    probabilities: list[float]         # length = rows*cols*layers, row-major
    block_size_m: tuple[float, float, float] | None = None  # (dx, dy, dz)

    @model_validator(mode="after")
    def _check_probabilities_length(self) -> BlockHeatmap:
        rows, cols, layers = self.grid_shape
        if rows <= 0 or cols <= 0 or layers <= 0:
            raise ValueError(
                f"grid_shape dimensions must all be > 0, got {self.grid_shape}"
            )
        expected = rows * cols * layers
        if len(self.probabilities) != expected:
            raise ValueError(
                f"probabilities length ({len(self.probabilities)}) "
                f"!= rows*cols*layers ({expected}) for grid_shape={self.grid_shape}"
            )
        for p in self.probabilities:
            if not (0.0 <= p <= 1.0):
                raise ValueError(f"probabilities must all be in [0, 1], got {p}")
        return self


class LocationResult(_DTOBase):
    """M3 위치 추정 결과 — 계층적 출력 (room → block → subblock → meter)."""

    request_id: str
    building_id: str
    household_id: str
    timestamp_ms: int

    # L1: room 단위 (MVP 필수)
    predicted_room_id: str
    confidence: float = Field(ge=0.0, le=1.0)
    room_probabilities: dict[str, float]

    # 출력 정교도 명시 (granularity_level)
    granularity_level: Literal["room", "block", "subblock", "meter"] = "room"

    # L2/L3: block 단위 (Stretch, optional)
    block_heatmap: BlockHeatmap | None = None

    # L4: meter 좌표 (Far Stretch, optional) — 방 로컬 좌표계 (x, y)
    estimated_position_m: tuple[float, float] | None = None
    position_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    position_radius_m: float | None = Field(default=None, ge=0.0)

    model_version: str
    inference_latency_ms: float = Field(ge=0.0)

    @model_validator(mode="after")
    def _check_granularity_consistency(self) -> LocationResult:
        # room_probabilities 값 0~1 체크
        for room_id, prob in self.room_probabilities.items():
            if not (0.0 <= prob <= 1.0):
                raise ValueError(
                    f"room_probabilities[{room_id}] = {prob} not in [0, 1]"
                )

        # predicted_room_id는 room_probabilities에 존재해야 함
        if self.predicted_room_id not in self.room_probabilities:
            raise ValueError(
                f"predicted_room_id '{self.predicted_room_id}' "
                f"not in room_probabilities keys"
            )

        # granularity_level과 채워진 필드 정합성
        if self.granularity_level in ("block", "subblock") and self.block_heatmap is None:
            raise ValueError(
                f"granularity_level='{self.granularity_level}'면 "
                f"block_heatmap이 필수"
            )
        if self.granularity_level == "meter" and self.estimated_position_m is None:
            raise ValueError(
                "granularity_level='meter'면 estimated_position_m이 필수"
            )
        return self


# ---------- 4. ScenarioPhase (M5) ----------

class ScenarioPhase(_DTOBase):
    """M5 Cold/Warm phase 판정 결과."""

    request_id: str
    building_id: str
    timestamp_ms: int

    phase: Literal["cold", "warm"]
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    # 판정 근거 (룰 기반: 가스/시간/CSI delta)
    triggered_by: list[Literal["gas_threshold", "elapsed_time", "csi_delta"]]
    gas_ppm: float | None = Field(default=None, ge=0.0)
    elapsed_sec: int | None = Field(default=None, ge=0)
    csi_delta: float | None = Field(default=None, ge=0.0)


# ---------- 5. InferenceBundle (통합) ----------

class InferenceBundle(_DTOBase):
    """평시·Cold·Warm 모드 통합 추론 결과 — M1+M2+M3+M5 묶음."""

    request_id: str
    building_id: str
    household_id: str
    timestamp_ms: int

    mode: Literal["normal", "cold", "warm", "scenario_b"]

    # 모델별 결과 (해당 모드에 사용된 것만)
    occupancy: OccupancyResult | None = None
    breathing: BreathingResult | None = None
    location: LocationResult | None = None
    phase: ScenarioPhase | None = None

    # 통합 verdict (가중치 적용 결과)
    integrated_verdict: Literal["clear", "not_clear", "unknown"]
    integrated_confidence: float = Field(ge=0.0, le=1.0)

    # 메타
    total_latency_ms: float = Field(ge=0.0)
    pipeline_version: str


# ---------- 6. LayoutRecommendation + NodeRecommendation (M6) ----------

class NodeRecommendation(_SubModel):
    """추천 설치 위치 1개."""

    rank: int = Field(ge=1)  # 1 = 가장 추천
    position_m: tuple[float, float, float]  # (x, y, z) — 방 좌표계, z=설치 높이
    room_id: str
    mount_surface: Literal[
        "wall_corner",
        "wall_center",
        "ceiling_center",
        "ceiling_corner",
        "entrance",
    ]

    # 점수 breakdown
    total_score: float = Field(ge=0.0, le=1.0)
    score_breakdown: dict[str, float]

    # 사람이 보는 근거
    reasoning_kr: str


class LayoutRecommendation(_DTOBase):
    """M6 Layout 추천 결과 — N개 추천 + 대안 layout."""

    request_id: str
    building_id: str
    floor_number: int

    n_nodes_requested: int = Field(ge=1)
    recommendations: list[NodeRecommendation]

    # 전체 layout 점수
    overall_score: float = Field(ge=0.0, le=1.0)
    overall_score_breakdown: dict[str, float]

    # 대안 (Stretch — Monte Carlo 사용 시 top-3)
    alternatives: list[list[NodeRecommendation]] = Field(default_factory=list)

    # 메타
    algorithm_used: Literal["rule_based", "monte_carlo"]
    processing_time_sec: float = Field(ge=0.0)

    # 경고 (예: "방 3개에 노드 0개 — 사각지대 우려")
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_recommendations_count(self) -> LayoutRecommendation:
        if len(self.recommendations) != self.n_nodes_requested:
            raise ValueError(
                f"recommendations length ({len(self.recommendations)}) "
                f"!= n_nodes_requested ({self.n_nodes_requested})"
            )
        # rank 중복·순서 검증 (1..N)
        ranks = sorted(r.rank for r in self.recommendations)
        if ranks != list(range(1, self.n_nodes_requested + 1)):
            raise ValueError(
                f"recommendations rank must be 1..{self.n_nodes_requested}, got {ranks}"
            )
        return self


# ---------- 7. Polygon.json sub-schemas (§4) ----------
# FloorplanResult.polygon_json 강타입을 위해 FloorplanResult 보다 위에 정의

class WallSegment(_SubModel):
    id: str
    start: tuple[float, float]   # (x, y) in meters
    end: tuple[float, float]
    thickness_m: float = Field(default=0.2, ge=0.0)


class DoorSegment(_SubModel):
    id: str
    position: tuple[float, float]
    width_m: float = Field(ge=0.0)
    rotation_deg: float
    connects_rooms: list[str]    # 연결된 room_id 2개

    @model_validator(mode="after")
    def _check_connects_rooms_count(self) -> DoorSegment:
        if len(self.connects_rooms) != 2:
            raise ValueError(
                f"connects_rooms must have exactly 2 room_ids, "
                f"got {len(self.connects_rooms)}"
            )
        return self


class WindowSegment(_SubModel):
    id: str
    position: tuple[float, float]
    width_m: float = Field(ge=0.0)
    rotation_deg: float
    in_wall_id: str


class RoomPolygon(_SubModel):
    id: str                      # room_id (예: "living_room")
    name_kr: str | None = None
    vertices: list[tuple[float, float]]  # 다각형 꼭짓점
    area_sqm: float = Field(ge=0.0)
    height_m: float = Field(default=2.4, ge=0.0)

    @model_validator(mode="after")
    def _check_vertices_min_count(self) -> RoomPolygon:
        if len(self.vertices) < 3:
            raise ValueError(
                f"RoomPolygon vertices must have ≥ 3 points, "
                f"got {len(self.vertices)}"
            )
        return self


class FloorplanPolygon(_DTOBase):
    """M4 Polygon.json 본체 — FloorplanResult.polygon_json에 임베딩되는 구조."""

    building_id: str
    floor_number: int

    # 단위·스케일
    unit: Literal["meter"] = "meter"
    scale_factor: float = Field(gt=0.0)  # 도면 → 실제 비율 (수동 입력)

    # 구조
    rooms: list[RoomPolygon]
    walls: list[WallSegment]
    doors: list[DoorSegment]
    windows: list[WindowSegment]

    # ESP 설치 좌표 (사용자 수동, 후속 PATCH로 업데이트)
    esp_node_positions: dict[str, tuple[float, float]] = Field(default_factory=dict)


# ---------- 8. FloorplanResult (M4) ----------

class FloorplanResult(_DTOBase):
    """M4 도면 영역분할 결과 — Polygon.json 래퍼."""

    request_id: str
    building_id: str
    floor_number: int

    polygon_json: FloorplanPolygon  # 강타입 (§4 — 잘못된 payload 차단)

    model_version: str
    processing_time_sec: float = Field(ge=0.0)
    confidence: float = Field(ge=0.0, le=1.0)

    warnings: list[str] = Field(default_factory=list)
    success: bool = True


# ---------- 8-A. OcrResultMessage (AI → BE, RabbitMQ payload, 5-11) ----------

class OcrResultMessage(_DTOBase):
    """AI → BE RabbitMQ OCR 결과 메시지 (실 contract).

    BE Kotlin `com.hereo.backend.floorplan.messaging.OcrResultMessage` 와 1:1.

    BE field 매핑:
      - floorPlanId    (Long)            → floor_plan_id   (int)
      - status         (Status enum)     → status          (Literal["SUCCESS","FAILED"])
      - mongoDocId     (String?)         → mongo_doc_id    (str | None, SUCCESS 시)
      - errorCode      (String?)         → error_code      (str | None, FAILED 시)
      - errorMessage   (String?)         → error_message   (str | None, FAILED 시)
      - computedAt     (OffsetDateTime)  → computed_at     (datetime, ISO 8601)

    BE 는 `@JsonInclude(NON_NULL)` 로 null 필드 직렬화 제외.
    AI 측은 None 직렬화 시 BE 가 graceful 무시. 본 schema 는 Pydantic 기본 동작 유지.

    GPU 가 polygon JSON 을 MongoDB `floor_plans` 컬렉션에 직접 저장 후
    `mongo_doc_id` 만 회신 (device-server-spec §3.3.2 정합).
    """

    floor_plan_id: int = Field(ge=1)
    status: Literal["SUCCESS", "FAILED"]

    # 5-12 합의: polygon JSON 을 RMQ 메시지에 직접 담아 BE 가 자체 저장 (Mongo INSERT 우회).
    # 향후 BE polygon 저장 API (HTTPS POST) 결정 시 mongo_doc_id 로 전환 검토.
    polygon_json: dict | None = None
    display_overlay_s3_key: str | None = None
    zone_index_s3_key: str | None = None
    zone_index_map_s3_key: str | None = None
    zone_index_map: dict[str, str] | None = None
    mongo_doc_id: str | None = None  # 5-10 호환 유지, 5-12 부터 unused
    error_code: str | None = None
    error_message: str | None = None

    computed_at: datetime

    @model_validator(mode="after")
    def _check_status_payload(self) -> "OcrResultMessage":
        """SUCCESS 면 polygon_json 또는 mongo_doc_id 필수, FAILED 면 error_code 필수."""
        if self.status == "SUCCESS" and not (self.polygon_json or self.mongo_doc_id):
            raise ValueError(
                "status=SUCCESS 인데 polygon_json/mongo_doc_id 둘 다 미지정"
            )
        if self.status == "FAILED" and not self.error_code:
            raise ValueError("status=FAILED 인데 error_code 미지정")
        return self


# ---------- 9. InferenceError (에러) ----------

class InferenceError(_DTOBase):
    """표준 에러 응답 (모든 추론 엔드포인트 공통)."""

    request_id: str
    timestamp_ms: int

    error_code: Literal[
        "INSUFFICIENT_FRAMES",
        "PREPROCESS_FAILED",
        "MODEL_NOT_LOADED",
        "MODEL_INFERENCE_FAILED",
        "TIMEOUT",
        "INVALID_INPUT",
        "GPU_UNAVAILABLE",
    ]
    error_message: str

    # 부분 결과 (가능한 경우)
    partial_bundle: InferenceBundle | None = None


__all__ = [
    "OcrResultMessage",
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
