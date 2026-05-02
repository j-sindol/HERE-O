package com.hereo.backend.incident.dto

import java.time.OffsetDateTime

data class CloseIncidentResponse(
    val incidentId: Long,
    val status: String,
    val endedAt: OffsetDateTime,
)
