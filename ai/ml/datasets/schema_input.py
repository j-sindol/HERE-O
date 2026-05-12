"""HERE:O AI 입력 DTO 정의 (Pydantic v2).

Source spec: docs/02-설계/AI-접점-DTO.md §2
경계: Edge(RasPi/ESP32) → BE(Spring Boot) → ai/ FastAPI 입력 계약.

DTO 구성 (8):
  MVP (6):
    - CSIFrame                       — ESP32 CSI 1프레임
    - ModuleHeartbeat                — 노드 생존 신호
    - GasSensorReading               — 가스/연기 센서 (Cold/Warm 판정)
    - FloorplanRequest               — 도면 OCR 요청 (M4)
    - InferenceRequest               — 통합 추론 요청 (CSIFrame 묶음)
    - LayoutRecommendationRequest    — Layout 추천 요청 (M6)

  Stretch (2):
    - FTMReading                     — WiFi FTM 거리 측정 (M3 Adv)
    - RadarReading                   — LD2410C 레이더 (M1·M2 보조)

  Helper:
    - LayoutConstraint               — LayoutRecommendationRequest sub-model

Note (2026-04-25): SyncSignal 제거 — 노션 통신 명세상 NTP+802.11 헤더 사용 (TDMA 미사용).

직렬화 정책 (spec §1-2):
  - JSON: REST API
  - msgpack: MQ payload (RabbitMQ)
  - schema_version: 모든 DTO 최상위 필수 (semver "MAJOR.MINOR.PATCH")
"""

from __future__ import annotations

from datetime import datetime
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
    """ESP32 1프레임 CSI (RasPi → BE → ai/).

    노션 통신 명세 §3 WebSocket csi_frame 페이로드 정합 — node_id는 정수.
    """

    building_id: str
    household_id: str
    node_id: int  # 노션 통신 명세 정합 (csi_frame.node_id: integer)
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
    node_id: int  # 노션 통신 명세 정합
    timestamp_ms: int

    status: Literal["alive", "degraded", "dead"]
    battery_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    rssi_dbm: int | None = None
    packet_loss_rate: float | None = Field(default=None, ge=0.0, le=1.0)

    temperature_c: float | None = None
    humidity_pct: float | None = Field(default=None, ge=0.0, le=100.0)


# ---------- 3. GasSensorReading ----------

class GasSensorReading(_DTOBase):
    """MQ-2 가스/연기 센서 (M5 Cold/Warm 판정)."""

    building_id: str
    household_id: str
    node_id: int  # 노션 통신 명세 정합
    timestamp_ms: int

    gas_ppm: float = Field(ge=0.0)
    smoke_density: float | None = Field(default=None, ge=0.0, le=1.0)


# ---------- 4. FloorplanRequest ----------

class FloorplanRequest(_DTOBase):
    """도면 업로드 → M4 OCR 요청 (AI 내부 표현).

    AI 모듈 내부 OCR 파이프라인(5-1/5-2/5-4.1/5-4.2)이 사용하는 형식.
    BE 실 contract(`OcrRequestMessage`)는 본 클래스와 다르며,
    `ocr_request_to_floorplan()` adapter 로 변환하여 사용한다 (5-11).
    """

    request_id: str
    building_id: str
    floor_number: int

    image_s3_url: str
    image_format: Literal["png", "jpg"]

    target_resolution_dpi: int = Field(default=200, ge=72, le=600)
    enable_polygon_simplification: bool = True

    callback_url: str | None = None


# ---------- 4-A. OcrRequestMessage (BE → AI, RabbitMQ payload, 5-11) ----------

class OcrRequestMessage(_DTOBase):
    """BE → AI RabbitMQ OCR 요청 메시지 (실 contract).

    BE Kotlin `com.hereo.backend.floorplan.messaging.OcrRequestMessage` 와 1:1.

    BE field 매핑:
      - floorPlanId     (Long)            → floor_plan_id (int)
      - buildingId      (Long)            → building_id   (int)
      - s3ImageKey      (String)          → s3_image_key  (str, path-style key)
      - requestedAt     (OffsetDateTime)  → requested_at  (datetime, ISO 8601)

    BE 자동 생성 S3 key 패턴: `floor_plans/{floor_plan_id}/plan.{ext}`.
    AI 내부 OCR 파이프라인 호출 시 `ocr_request_to_floorplan()` 으로 변환.
    """

    floor_plan_id: int = Field(ge=1)
    building_id: int = Field(ge=1)
    category: Literal["FLOOR", "HOME"]
    s3_image_key: str = Field(min_length=1)
    requested_at: datetime


def ocr_request_to_floorplan(
    msg: OcrRequestMessage,
    bucket: str,
    region: str,
    floor_number: int = 0,
) -> FloorplanRequest:
    """BE OcrRequestMessage → AI 내부 FloorplanRequest 변환.

    AI 내부 OCR 파이프라인(5-1/5-2/5-4.1/5-4.2)은 기존 `FloorplanRequest` 형식을
    그대로 사용한다. 본 adapter 가 호출부 영향 없이 BE 메시지를 변환.

    Args:
        msg:           BE 발신 메시지
        bucket:        AWS S3 bucket 이름 (env `AWS_S3_BUCKET`)
        region:        AWS region (env `AWS_REGION`, 예: "ap-northeast-2")
        floor_number:  BE 미전달 필드. 호출자가 별도 제공 (default 0).
                       AI 내부 polygon 출력 매칭 등 필요한 경우 설정.

    Returns:
        AI 내부 호출용 FloorplanRequest

    Raises:
        ValueError: s3_image_key 가 확장자를 포함하지 않거나 png/jpg 외 포맷
    """
    if "." not in msg.s3_image_key:
        raise ValueError(
            f"s3_image_key 확장자 없음: {msg.s3_image_key!r} (예: 'floor_plans/42/plan.png')"
        )
    ext = msg.s3_image_key.rsplit(".", 1)[-1].lower()
    if ext == "jpeg":
        ext = "jpg"
    if ext not in ("png", "jpg"):
        raise ValueError(
            f"지원되지 않는 image_format={ext!r} (s3_image_key={msg.s3_image_key!r}). "
            "FloorplanRequest 는 png/jpg 만 허용."
        )

    image_s3_url = f"https://{bucket}.s3.{region}.amazonaws.com/{msg.s3_image_key}"

    return FloorplanRequest(
        request_id=str(msg.floor_plan_id),
        building_id=str(msg.building_id),
        floor_number=floor_number,
        image_s3_url=image_s3_url,
        image_format=ext,  # type: ignore[arg-type]  # Literal["png","jpg"] narrow
    )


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
    node_id: int  # 노션 통신 명세 정합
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

    frames: list[CSIFrame] = Field(min_length=1)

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
    "GasSensorReading",
    "FloorplanRequest",
    "OcrRequestMessage",
    "ocr_request_to_floorplan",
    "LayoutConstraint",
    "LayoutRecommendationRequest",
    "FTMReading",
    "RadarReading",
    "InferenceRequest",
]
