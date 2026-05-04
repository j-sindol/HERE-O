package com.hereo.backend.baseline.dto

import java.time.OffsetDateTime
import java.util.UUID

data class TriggerBaselineResponse(
    val homeId: String,
    val sessionId: UUID,
    val triggeredAt: OffsetDateTime,
)
