package com.hereo.backend.incident.dto

import java.time.OffsetDateTime

data class IncidentSnapshotInfo(
    val snapshotAt: OffsetDateTime,
    val homeId: String,
    val personCount: Int,
    val status: String,
    val personPositions: List<Any>,
    val aliveNodeEspNums: List<Int>,
)
