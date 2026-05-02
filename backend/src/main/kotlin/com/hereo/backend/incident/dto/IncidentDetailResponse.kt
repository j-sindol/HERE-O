package com.hereo.backend.incident.dto

import com.fasterxml.jackson.annotation.JsonInclude
import java.time.OffsetDateTime

@JsonInclude(JsonInclude.Include.NON_NULL)
data class IncidentDetailResponse(
    val incidentId: Long,
    val buildingId: Long,
    val mode: String,
    val status: String,
    val startedAt: OffsetDateTime,
    val lastUpdatedAt: OffsetDateTime,
    val endedAt: OffsetDateTime?,
    val endedBy: String?,
    val ignitionHomeId: String,
    val snapshots: List<IncidentSnapshotInfo>,
)
