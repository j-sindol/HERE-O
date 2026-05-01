package com.hereo.backend.repository

import com.hereo.backend.entity.Floor
import com.hereo.backend.entity.FloorId
import org.springframework.data.jpa.repository.JpaRepository

interface FloorRepository : JpaRepository<Floor, FloorId> {
    fun findAllByBuildingIdOrderByFloorNumberAsc(buildingId: Long): List<Floor>
}
