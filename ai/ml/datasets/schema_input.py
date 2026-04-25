"""HERE:O AI 입력 DTO 정의 (Pydantic v2).

Source spec: docs/02-설계/AI-접점-DTO.md §2
경계: Edge(RasPi/ESP32) → BE(Spring Boot) → ai/ FastAPI 입력 계약.

DTO 구성 (9):
  MVP (7):
    - CSIFrame                       — ESP32 CSI 1프레임
    - ModuleHeartbeat                — 노드 생존 신호
    - SyncSignal                     — TDMA 동기화
    - GasSensorReading               — 가스/연기 센서 (Cold/Warm 판정)
    - FloorplanRequest               — 도면 OCR 요청 (M4)
    - InferenceRequest               — 통합 추론 요청 (CSIFrame 묶음)
    - LayoutRecommendationRequest    — Layout 추천 요청 (M6)

  Stretch (2):
    - FTMReading                     — WiFi FTM 거리 측정 (M3 Adv)
    - RadarReading                   — LD2410C 레이더 (M1·M2 보조)

  Helper:
    - LayoutConstraint               — LayoutRecommendationRequest sub-model

직렬화 정책 (spec §1-2):
  - JSON: REST API
  - msgpack: MQ payload (RabbitMQ)
  - schema_version: 모든 DTO 최상위 필수 (semver "MAJOR.MINOR.PATCH")
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ---------- 기본 설정 ----------

class _DTOBase(BaseModel):
    """모든 입력 DTO 공통 베이스.

    - extra="forbid": 정의되지 않은 필드 거부 (계약 명시성 ↑)
    - schema_version: semver 1.0.0 (spec §1-3)
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    schema_version: str = "1.0.0"


# ---------- 1. CSIFrame ----------

class CSIFrame(_DTOBase):
    """ESP32 1프레임 CSI (RasPi → BE → ai/)."""

    building_id: str
    household_id: str
    node_id: str
    link_id: str

    timestamp_ms: int
    sequence_number: int

    subcarrier_count: int = Field(ge=1)
    amplitude: list[float]
    phase: list[float]

    channel: int = Field(ge=1, le=13)  # spec §2-1: 1~13 for 2.4GHz
    rssi_dbm: int

    antenna_index: int = 0
    bandwidth_mhz: int = 20

    @model_validator(mode="after")
    def _check_subcarrier_lengths(self) -> CSIFrame:
        if len(self.amplitude) != self.subcarrier_count:
            raise ValueError(
                f"amplitude length ({len(self.amplitude)}) "
                f"!= subcarrier_count ({self.subcarrier_count})"
            )
        if len(self.phase) != self.subcarrier_count:
            raise ValueError(
                f"phase length ({len(self.phase)}) "
                f"!= subcarrier_count ({self.subcarrier_count})"
            )
        return self


# ---------- 2. ModuleHeartbeat ----------

class ModuleHeartbeat(_DTOBase):
    """ESP32 노드 생존 신호 (alive/degraded/dead)."""

    building_id: str
    household_id: str
    node_id: str
    timestamp_ms: int

    status: Literal["alive", "degraded", "dead"]
    battery_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    rssi_dbm: int | None = None
    packet_loss_rate: float | None = Field(default=None, ge=0.0, le=1.0)

    temperature_c: float | None = None
    humidity_pct: float | None = Field(default=None, ge=0.0, le=100.0)


# ---------- 3. SyncSignal ----------

class SyncSignal(_DTOBase):
    """노드 간 시간 동기화 (TDMA 측정 시)."""

    building_id: str
    household_id: str
    sync_master_node_id: str
    timestamp_ms: int

    epoch_id: int
    slot_us: int = Field(ge=1)
    drift_ms: float


# ---------- 4. GasSensorReading ----------

class GasSensorReading(_DTOBase):
    """MQ-2 가스/연기 센서 (M5 Cold/Warm 판정)."""

    building_id: str
    household_id: str
    node_id: str
    timestamp_ms: int

    gas_ppm: float = Field(ge=0.0)
    smoke_density: float | None = Field(default=None, ge=0.0, le=1.0)


# ---------- 5. FloorplanRequest ----------

class FloorplanRequest(_DTOBase):
    """도면 업로드 → M4 OCR 요청."""

    request_id: str
    building_id: str
    floor_number: int

    image_s3_url: str
    image_format: Literal["png", "jpg", "pdf"]

    target_resolution_dpi: int = Field(default=200, ge=72, le=600)
    enable_polygon_simplification: bool = True

    callback_url: str | None = None


# ---------- 6. LayoutRecommendationRequest (+ LayoutConstraint) ----------

class LayoutConstraint(BaseModel):
    """LayoutRecommendationRequest sub-model — 사용자 배치 제약."""

    model_config = ConfigDict(extra="forbid")

    must_include_rooms: list[str] = Field(default_factory=list)
    exclude_rooms: list[str] = Field(default_factory=list)
    prefer_ceiling: bool = False
    prefer_wall: bool = False
    min_distance_m: float = Field(default=1.5, ge=0.0)


class LayoutRecommendationRequest(_DTOBase):
    """M4 OCR 완료 후 추천 위치 요청 (M6)."""

    request_id: str
    building_id: str
    floor_number: int

    polygon_json: dict
    n_nodes: int = Field(ge=1)

    constraint: LayoutConstraint | None = None
    algorithm: Literal["rule_based", "monte_carlo"] = "rule_based"

    callback_url: str | None = None


# ---------- 7. FTMReading (Stretch) ----------

class FTMReading(_DTOBase):
    """WiFi FTM 거리 측정 (M3 위치 정교화 — Adv)."""

    building_id: str
    household_id: str
    node_pair: tuple[str, str]
    timestamp_ms: int

    distance_m: float = Field(ge=0.0)
    distance_std_m: float | None = Field(default=None, ge=0.0)
    rtt_ns: int | None = None

    measurement_count: int = Field(default=1, ge=1)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


# ---------- 8. RadarReading (Stretch) ----------

class RadarReading(_DTOBase):
    """LD2410C 24GHz 레이더 (M1·M2 보조)."""

    building_id: str
    household_id: str
    node_id: str
    timestamp_ms: int

    presence_detected: bool
    motion_detected: bool

    distance_cm: float | None = Field(default=None, ge=0.0)
    energy_static: int | None = Field(default=None, ge=0)
    energy_motion: int | None = Field(default=None, ge=0)

    mode: Literal["normal", "engineering"] = "normal"


# ---------- 9. InferenceRequest ----------

class InferenceRequest(_DTOBase):
    """BE → ai/ 통합 분석 요청 (CSIFrame 묶음 + 보조 센서)."""

    request_id: str
    building_id: str
    household_id: str

    mode: Literal["normal", "cold", "warm", "scenario_b"]

    window_start_ms: int
    window_end_ms: int

    frames: list[CSIFrame]

    gas_readings: list[GasSensorReading] = Field(default_factory=list)
    ftm_readings: list[FTMReading] = Field(default_factory=list)
    radar_readings: list[RadarReading] = Field(default_factory=list)

    requested_models: list[Literal["m1", "m2", "m3", "m5"]] = Field(
        default_factory=lambda: ["m1", "m2", "m3"]
    )

    @model_validator(mode="after")
    def _check_window_order(self) -> InferenceRequest:
        if self.window_start_ms > self.window_end_ms:
            raise ValueError(
                f"window_start_ms ({self.window_start_ms}) "
                f"must be <= window_end_ms ({self.window_end_ms})"
            )
        return self


__all__ = [
    "CSIFrame",
    "ModuleHeartbeat",
    "SyncSignal",
    "GasSensorReading",
    "FloorplanRequest",
    "LayoutConstraint",
    "LayoutRecommendationRequest",
    "FTMReading",
    "RadarReading",
    "InferenceRequest",
]
