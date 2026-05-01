package com.hereo.backend.building.dto

import java.time.OffsetDateTime

data class CreateBuildingResponse(
    val buildingId: Long,
    val name: String,
    val address: String,
    val floorCount: Int,
    val totalHomeCount: Int,
    val createdAt: OffsetDateTime,
)
