package com.hereo.backend.repository

import com.hereo.backend.entity.IncidentOccupancySnapshot
import org.springframework.data.jpa.repository.JpaRepository

interface IncidentOccupancySnapshotRepository : JpaRepository<IncidentOccupancySnapshot, Long> {
    fun findAllByIncidentIdOrderBySnapshotAtAsc(incidentId: Long): List<IncidentOccupancySnapshot>
}
