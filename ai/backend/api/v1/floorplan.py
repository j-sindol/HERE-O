"""Floorplan smoke endpoint — `/api/v1/floorplan/process`.

운영 OCR 경로가 아님. 실제 OCR은 RabbitMQ STOMP-WSS worker(`ai/ml/serve/ocr_worker/`)가
담당. 본 라우터는 BE↔AI HTTP 계약 검증·smoke 용도.

`extra="ignore"` 적용 — BE camelCase / `s3_image_url` 등 추가 필드는 흡수만.
"""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from ...services.ocr_shadow_publisher import (
    OcrShadowPublishError,
    publish_ocr_request_shadow,
)
from ...schemas.floorplan import (
    FloorplanAcceptedResponse,
    FloorplanOcrAcceptedResponse,
    FloorplanOcrRequestPayload,
    FloorplanOcrResultPayload,
    FloorplanOcrResultValidationResponse,
    FloorplanProcessRequest,
)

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


@router.post(
    "/ocr/request",
    response_model=FloorplanOcrAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def floorplan_ocr_request(
    req: FloorplanOcrRequestPayload,
) -> FloorplanOcrAcceptedResponse:
    mq_msg = req.to_mq_message()
    try:
        publish_result = publish_ocr_request_shadow(req.to_mq_publish_payload())
    except OcrShadowPublishError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "error_code": "OCR_MQ_SHADOW_PUBLISH_FAILED",
                "error_message": str(exc),
            },
        ) from exc
    return FloorplanOcrAcceptedResponse(
        floor_plan_id=mq_msg.floor_plan_id,
        building_id=mq_msg.building_id,
        request_id=str(mq_msg.floor_plan_id),
        published=publish_result.published,
        routed=publish_result.routed,
        publisher=publish_result.publisher,
    )


@router.post(
    "/ocr/result/validate",
    response_model=FloorplanOcrResultValidationResponse,
)
async def floorplan_ocr_result_validate(
    req: FloorplanOcrResultPayload,
) -> FloorplanOcrResultValidationResponse:
    mq_msg = req.to_mq_message()
    return FloorplanOcrResultValidationResponse(
        floor_plan_id=mq_msg.floor_plan_id,
        status=mq_msg.status,
        has_polygon_json=mq_msg.polygon_json is not None,
        has_mongo_doc_id=mq_msg.mongo_doc_id is not None,
        error_code=mq_msg.error_code,
    )
