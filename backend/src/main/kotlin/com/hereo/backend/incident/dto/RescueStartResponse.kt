package com.hereo.backend.incident.dto

import java.time.OffsetDateTime

data class RescueStartResponse(
    val incidentId: Long,
    val homeId: String,
    val mode: String,
    val startedAt: OffsetDateTime,
)
