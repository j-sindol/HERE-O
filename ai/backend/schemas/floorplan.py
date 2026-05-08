"""Backend 전용 floorplan schemas — `/api/v1/floorplan/process` smoke endpoint용.

`OcrRequestMessage`(extra="forbid")는 본 DTO 정의 변경 없이 두고,
HTTP route는 `extra="ignore"`로 BE camelCase / `s3_image_url` 등 추가 필드를 흡수.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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
