package com.hereo.backend.floorplan.messaging

import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime

/**
 * device-server-spec §3.3.2 `hereo.ocr.result` payload.
 * GPU 가 polygon JSON 을 본 메시지에 담아 전달 → BE 가 MongoDB floor_plans 컬렉션에 저장.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
data class OcrResultMessage(
    val floorPlanId: Long,
    val status: Status,
    val polygonJson: Any? = null,
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime,
) {
    enum class Status { SUCCESS, FAILED }
}
