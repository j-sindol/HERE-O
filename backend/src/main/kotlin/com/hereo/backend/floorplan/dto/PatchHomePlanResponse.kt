package com.hereo.backend.floorplan.dto

data class PatchHomePlanResponse(
    val homeId: String,
    val homePlanRef: String?,
    val floorPlanZoneId: String?,
)
