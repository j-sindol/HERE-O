package com.hereo.backend.repository

import com.hereo.backend.entity.IncidentOccupancySnapshot
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param

interface IncidentOccupancySnapshotRepository : JpaRepository<IncidentOccupancySnapshot, Long> {
    fun findAllByIncidentIdOrderBySnapshotAtAsc(incidentId: Long): List<IncidentOccupancySnapshot>

    /** 각 (incidentId, homeId) 별 가장 최근 snapshot 한 건씩. */
    @Query(
        """
        SELECT s FROM IncidentOccupancySnapshot s
        WHERE s.incidentId IN :incidentIds
          AND s.snapshotAt = (
            SELECT MAX(s2.snapshotAt) FROM IncidentOccupancySnapshot s2
            WHERE s2.incidentId = s.incidentId AND s2.homeId = s.homeId
          )
        """
    )
    fun findLatestPerIncidentHome(
        @Param("incidentIds") incidentIds: Collection<Long>,
    ): List<IncidentOccupancySnapshot>
}
