package com.hereo.backend.building.dto

data class BuildingSearchItem(
    val buildingId: Long,
    val name: String,
    val address: String,
    val floorCount: Int,
    val hasActiveIncident: Boolean,
)
