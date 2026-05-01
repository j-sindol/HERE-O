package com.hereo.backend.floorplan.dto

import jakarta.validation.constraints.NotNull

data class MapFloorPlanRequest(
    @field:NotNull
    val floorPlanId: Long,
)
