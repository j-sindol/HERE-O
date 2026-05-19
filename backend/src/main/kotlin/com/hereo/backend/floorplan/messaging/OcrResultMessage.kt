package com.hereo.backend.floorplan.messaging

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime

/**
 * device-server-spec §3.3.2 `hereo.ocr.result` payload.
 * AI 5-12 합의: GPU 가 polygon JSON 을 MQ 메시지에 직접 담아 전달 → BE 가 MongoDB 저장.
 *
 * Sprint 7: FLOOR 도면 pixel overlay 자산 필드 추가.
 *   - `displayOverlayS3Key`: S3 키 (반투명 zone overlay PNG)
 *   - `zoneIndexS3Key`: S3 키 (hover/click 판정용 zone index PNG)
 *   - `zoneIndexMap`: RGB/정수 ID → zoneId 매핑
 * AI 가 산출하지 않으면 null. 셋 다 채워야 FE 가 image hover/click 모드로 전환됨.
 *
 * AI 측 producer 는 snake_case (`display_overlay_s3_key`, `zone_index_s3_key`, `zone_index_map`)
 * 로 발행. Jackson PropertyNamingStrategies.SNAKE_CASE 가 ObjectMapper 에 설정되어 있어
 * 위 camelCase 필드로 자동 매핑됨.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
@JsonIgnoreProperties(ignoreUnknown = true)
data class OcrResultMessage(
    val floorPlanId: Long,
    val status: Status,
    val polygonJson: Any? = null,
    val displayOverlayS3Key: String? = null,
    val zoneIndexS3Key: String? = null,
    val zoneIndexMap: Map<String, String>? = null,
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime? = null,
) {
    enum class Status { SUCCESS, FAILED }
}
