package com.hereo.backend.incident.dto

import com.hereo.backend.entity.PersonPosition
import java.time.OffsetDateTime

data class IncidentSnapshotInfo(
    val snapshotAt: OffsetDateTime,
    val homeId: String,
    val personCount: Int,
    val status: String,
    val personPositions: List<PersonPosition>,
    val aliveNodeEspNums: List<Int>,
)
