package com.hereo.backend.floorplan.dto

import jakarta.validation.constraints.NotBlank

data class CommitFloorPlanRequest(
    @field:NotBlank
    val imageUrl: String,
)
