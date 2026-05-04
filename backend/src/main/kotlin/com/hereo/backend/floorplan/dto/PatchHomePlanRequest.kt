package com.hereo.backend.floorplan.dto

import jakarta.validation.constraints.Size

data class PatchHomePlanRequest(
    val floorPlanId: Long? = null,

    @field:Size(max = 50)
    val zoneId: String? = null,
)
