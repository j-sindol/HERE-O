package com.hereo.backend.repository

import com.hereo.backend.entity.Home
import org.springframework.data.jpa.repository.JpaRepository

interface HomeRepository : JpaRepository<Home, String> {
    fun findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(buildingId: Long): List<Home>
    fun countByBuildingIdAndDeletedAtIsNull(buildingId: Long): Long
    fun findByHomeIdAndDeletedAtIsNull(homeId: String): Home?
}
