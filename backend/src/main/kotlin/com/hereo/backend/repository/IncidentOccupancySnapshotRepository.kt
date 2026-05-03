package com.hereo.backend.repository

import com.hereo.backend.entity.IncidentOccupancySnapshot
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param

interface IncidentOccupancySnapshotRepository : JpaRepository<IncidentOccupancySnapshot, Long> {
    fun findAllByIncidentIdOrderBySnapshotAtAsc(incidentId: Long): List<IncidentOccupancySnapshot>

    /**
     * 각 (incidentId, homeId) 별 가장 최근 snapshot 한 건씩.
     * DISTINCT ON + idx_ios_incident_home_snap 인덱스를 활용하여 단일 스캔으로 처리.
     */
    @Query(
        value = """
        SELECT DISTINCT ON (incident_id, home_id) *
        FROM incident_occupancy_snapshot
        WHERE incident_id IN :incidentIds
        ORDER BY incident_id, home_id, snapshot_at DESC
        """,
        nativeQuery = true,
    )
    fun findLatestPerIncidentHome(
        @Param("incidentIds") incidentIds: Collection<Long>,
    ): List<IncidentOccupancySnapshot>
}
