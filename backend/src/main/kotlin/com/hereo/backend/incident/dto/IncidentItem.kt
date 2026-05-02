package com.hereo.backend.incident.dto

import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime

@JsonInclude(JsonInclude.Include.NON_NULL)
data class IncidentItem(
    val incidentId: Long,
    val buildingId: Long,
    val buildingName: String,
    val address: String,
    val mode: String,
    val status: String,
    val startedAt: OffsetDateTime,
    val endedAt: OffsetDateTime?,
    val lastUpdatedAt: OffsetDateTime,
    val ignitionHomeId: String,
    val activeHomeCount: Int,
    val signalLoss: Boolean,
)
