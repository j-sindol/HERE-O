package com.hereo.backend.floorplan.messaging

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime

/**
 * device-server-spec §3.3.2 `hereo.ocr.result` payload.
 * AI 5-12 합의: GPU 가 polygon JSON 을 MQ 메시지에 직접 담아 전달 → BE 가 MongoDB 저장.
 *
 * Sprint 7: FLOOR 도면 pixel overlay 자산 필드 추가.
 *   - `displayOverlayKey`: S3 키 (반투명 zone overlay PNG)
 *   - `zoneIndexKey`: S3 키 (hover/click 판정용 zone index PNG)
 *   - `zoneIndexMap`: RGB/정수 ID → zoneId 매핑
 * AI 가 산출하지 않으면 null. 셋 다 채워야 FE 가 image hover/click 모드로 전환됨.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
@JsonIgnoreProperties(ignoreUnknown = true)
data class OcrResultMessage(
    val floorPlanId: Long,
    val status: Status,
    val polygonJson: Any? = null,
    val displayOverlayKey: String? = null,
    val zoneIndexKey: String? = null,
    val zoneIndexMap: Map<String, String>? = null,
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime? = null,
) {
    enum class Status { SUCCESS, FAILED }
}
