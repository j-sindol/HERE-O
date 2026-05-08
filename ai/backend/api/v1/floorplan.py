"""Floorplan smoke endpoint — `/api/v1/floorplan/process`.

운영 OCR 경로가 아님. 실제 OCR은 RabbitMQ STOMP-WSS worker(`ai/ml/serve/ocr_worker/`)가
담당. 본 라우터는 BE↔AI HTTP 계약 검증·smoke 용도.

`extra="ignore"` 적용 — BE camelCase / `s3_image_url` 등 추가 필드는 흡수만.
"""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from ...schemas.floorplan import FloorplanAcceptedResponse, FloorplanProcessRequest

router = APIRouter(prefix="/api/v1/floorplan", tags=["floorplan"])


@router.post(
    "/process",
    response_model=FloorplanAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def floorplan_process(req: FloorplanProcessRequest) -> JSONResponse:
    body = FloorplanAcceptedResponse(
        accepted=True,
        floor_plan_id=req.floor_plan_id,
        request_id=str(req.floor_plan_id),
    )
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content=body.model_dump(mode="json"),
    )
