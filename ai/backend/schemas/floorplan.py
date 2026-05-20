"""Backend 전용 floorplan schemas — `/api/v1/floorplan/process` smoke endpoint용.

`OcrRequestMessage`(extra="forbid")는 본 DTO 정의 변경 없이 두고,
HTTP route는 `extra="ignore"`로 BE camelCase / `s3_image_url` 등 추가 필드를 흡수.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from ml.datasets import OcrRequestMessage, OcrResultMessage


class FloorplanProcessRequest(BaseModel):
    """BE → AI HTTP body. `OcrRequestMessage` 4 필드 + extra ignore."""

    model_config = ConfigDict(extra="ignore")

    floor_plan_id: int = Field(ge=1)
    building_id: int = Field(ge=1)
    s3_image_key: str = Field(min_length=1)
    requested_at: datetime


class FloorplanAcceptedResponse(BaseModel):
    """smoke endpoint ack — 운영 OCR enqueue 아님."""

    model_config = ConfigDict(extra="forbid")

    accepted: bool = True
    floor_plan_id: int
    request_id: str
    note: str = (
        "smoke endpoint - no real OCR enqueue. "
        "Production OCR uses STOMP-WSS worker."
    )


class FloorplanOcrRequestPayload(BaseModel):
    """HTTP shadow payload matching the current BE -> GPU OCR MQ request."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    floor_plan_id: int = Field(
        ge=1,
        validation_alias=AliasChoices("floor_plan_id", "floorPlanId"),
    )
    building_id: int = Field(
        ge=1,
        validation_alias=AliasChoices("building_id", "buildingId"),
    )
    category: Literal["FLOOR", "HOME"]
    s3_image_key: str = Field(
        min_length=1,
        validation_alias=AliasChoices("s3_image_key", "s3ImageKey"),
    )
    s3_image_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("s3_image_url", "s3ImageUrl"),
    )
    requested_at: datetime = Field(
        validation_alias=AliasChoices("requested_at", "requestedAt"),
    )

    def to_mq_message(self) -> OcrRequestMessage:
        """Return the strict AI-side MQ DTO used by the GPU worker."""
        return OcrRequestMessage(
            floor_plan_id=self.floor_plan_id,
            building_id=self.building_id,
            category=self.category,
            s3_image_key=self.s3_image_key,
            requested_at=self.requested_at,
        )

    def to_mq_publish_payload(self) -> dict[str, Any]:
        """Return the JSON shape currently published by BE to `ocr.request`."""
        payload: dict[str, Any] = {
            "floor_plan_id": self.floor_plan_id,
            "building_id": self.building_id,
            "category": self.category,
            "s3_image_key": self.s3_image_key,
            "requested_at": self.requested_at.isoformat(),
        }
        if self.s3_image_url is not None:
            payload["s3_image_url"] = self.s3_image_url
        return payload


class FloorplanOcrAcceptedResponse(BaseModel):
    """FastAPI shadow acceptance response for an OCR request payload."""

    model_config = ConfigDict(extra="forbid")

    accepted: bool = True
    floor_plan_id: int
    building_id: int
    request_id: str
    status: Literal["ACCEPTED"] = "ACCEPTED"
    transport: Literal["fastapi_shadow"] = "fastapi_shadow"
    mq_exchange: str = "hereo.direct"
    mq_request_routing_key: str = "ocr.request"
    mq_result_routing_key: str = "ocr.result"
    published: bool = False
    routed: bool | None = None
    publisher: Literal["disabled", "rabbitmq_management"] = "disabled"
    note: str = (
        "shadow acceptance only - no production OCR enqueue. "
        "Current production path remains BE -> MQ -> GPU worker."
    )


class FloorplanOcrResultPayload(BaseModel):
    """HTTP shadow payload matching the current GPU -> BE OCR MQ result."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    floor_plan_id: int = Field(
        ge=1,
        validation_alias=AliasChoices("floor_plan_id", "floorPlanId"),
    )
    status: Literal["SUCCESS", "FAILED"]
    polygon_json: dict[str, Any] | None = Field(
        default=None,
        validation_alias=AliasChoices("polygon_json", "polygonJson"),
    )
    display_overlay_s3_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("display_overlay_s3_key", "displayOverlayS3Key"),
    )
    zone_index_s3_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("zone_index_s3_key", "zoneIndexS3Key"),
    )
    zone_index_map_s3_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("zone_index_map_s3_key", "zoneIndexMapS3Key"),
    )
    zone_index_map: dict[str, str] | None = Field(
        default=None,
        validation_alias=AliasChoices("zone_index_map", "zoneIndexMap"),
    )
    mongo_doc_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("mongo_doc_id", "mongoDocId"),
    )
    error_code: str | None = Field(
        default=None,
        validation_alias=AliasChoices("error_code", "errorCode"),
    )
    error_message: str | None = Field(
        default=None,
        validation_alias=AliasChoices("error_message", "errorMessage"),
    )
    computed_at: datetime = Field(
        validation_alias=AliasChoices("computed_at", "computedAt"),
    )

    @model_validator(mode="after")
    def _check_status_payload(self) -> "FloorplanOcrResultPayload":
        if self.status == "SUCCESS" and not (self.polygon_json or self.mongo_doc_id):
            raise ValueError("status=SUCCESS requires polygon_json or mongo_doc_id")
        if self.status == "FAILED" and not self.error_code:
            raise ValueError("status=FAILED requires error_code")
        return self

    def to_mq_message(self) -> OcrResultMessage:
        """Return the strict AI-side MQ DTO used by the result publisher."""
        return OcrResultMessage(
            floor_plan_id=self.floor_plan_id,
            status=self.status,
            polygon_json=self.polygon_json,
            display_overlay_s3_key=self.display_overlay_s3_key,
            zone_index_s3_key=self.zone_index_s3_key,
            zone_index_map_s3_key=self.zone_index_map_s3_key,
            zone_index_map=self.zone_index_map,
            mongo_doc_id=self.mongo_doc_id,
            error_code=self.error_code,
            error_message=self.error_message,
            computed_at=self.computed_at,
        )


class FloorplanOcrResultValidationResponse(BaseModel):
    """Contract validation summary for a GPU -> BE OCR result payload."""

    model_config = ConfigDict(extra="forbid")

    valid: bool = True
    floor_plan_id: int
    status: Literal["SUCCESS", "FAILED"]
    has_polygon_json: bool
    has_mongo_doc_id: bool
    error_code: str | None = None
    contract: Literal["OcrResultMessage"] = "OcrResultMessage"
    note: str = (
        "contract validation only - no BE MongoDB write and no STOMP push."
    )
