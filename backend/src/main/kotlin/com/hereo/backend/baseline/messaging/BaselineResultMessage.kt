package com.hereo.backend.baseline.messaging

import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime
import java.util.UUID

/**
 * device-server-spec §3.2.2 `hereo.baseline.result` payload.
 * status=SUCCESS 일 때 baseline 필드, FAILED 일 때 error_code/error_message 채워진다.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
data class BaselineResultMessage(
    val sessionId: UUID,
    val homeId: String,
    val status: Status,
    val baseline: ControlBaselinePayload? = null,
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime,
) {
    enum class Status { SUCCESS, FAILED }
}
