package com.hereo.backend.floorplan.messaging

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime

/**
 * device-server-spec §3.3.2 `hereo.ocr.result` payload.
 * AI 5-12 합의: GPU 가 polygon JSON 을 MQ 메시지에 직접 담아 전달 → BE 가 MongoDB 저장.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
@JsonIgnoreProperties(ignoreUnknown = true)
data class OcrResultMessage(
    val floorPlanId: Long,
    val status: Status,
    val polygonJson: Any? = null,
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime? = null,
) {
    enum class Status { SUCCESS, FAILED }
}
