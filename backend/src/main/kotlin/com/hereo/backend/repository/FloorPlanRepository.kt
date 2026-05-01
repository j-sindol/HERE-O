package com.hereo.backend.repository

import com.hereo.backend.entity.FloorPlan
import org.springframework.data.jpa.repository.JpaRepository

interface FloorPlanRepository : JpaRepository<FloorPlan, Long> {
    fun findAllByBuildingId(buildingId: Long): List<FloorPlan>
}
