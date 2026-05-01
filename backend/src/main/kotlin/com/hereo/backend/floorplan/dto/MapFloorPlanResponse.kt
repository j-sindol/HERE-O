package com.hereo.backend.floorplan.dto

data class MapFloorPlanResponse(
    val buildingId: Long,
    val floorNumber: Int,
    val floorPlanRef: String,
)
