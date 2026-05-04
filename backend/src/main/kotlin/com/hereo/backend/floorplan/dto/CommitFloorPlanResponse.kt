package com.hereo.backend.floorplan.dto

data class CommitFloorPlanResponse(
    val floorPlanId: Long,
    val planRef: String,
    val ocrStatus: String,
)
