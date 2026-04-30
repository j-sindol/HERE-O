package com.hereo.backend.repository

import com.hereo.backend.entity.Incident
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param

interface IncidentRepository : JpaRepository<Incident, Long> {

    @Query(
        """
        SELECT DISTINCT i.buildingId FROM Incident i
        WHERE i.status = com.hereo.backend.entity.Incident.Status.ACTIVE
          AND i.buildingId IN :buildingIds
        """
    )
    fun findActiveBuildingIdsIn(@Param("buildingIds") buildingIds: List<Long>): List<Long>

    fun findFirstByBuildingIdAndStatusOrderByStartedAtDesc(
        buildingId: Long,
        status: Incident.Status,
    ): Incident?
}
