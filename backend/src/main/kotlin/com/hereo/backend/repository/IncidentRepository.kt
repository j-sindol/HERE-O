package com.hereo.backend.repository

import com.hereo.backend.entity.Incident
import org.springframework.data.domain.Page
import org.springframework.data.domain.Pageable
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param
import java.time.OffsetDateTime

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

    fun findAllByStatus(status: Incident.Status): List<Incident>

    fun findAllByBuildingIdInAndStatus(
        buildingIds: Collection<Long>,
        status: Incident.Status,
    ): List<Incident>

    @Query(
        """
        SELECT i FROM Incident i
        WHERE (CAST(:status AS string) IS NULL OR i.status = :status)
          AND (CAST(:buildingId AS long) IS NULL OR i.buildingId = :buildingId)
          AND (CAST(:mode AS string) IS NULL OR i.mode = :mode)
          AND (CAST(:fromTs AS timestamp) IS NULL OR i.startedAt >= :fromTs)
          AND (CAST(:toTs AS timestamp) IS NULL OR i.startedAt <= :toTs)
        ORDER BY i.startedAt DESC
        """
    )
    fun search(
        @Param("status") status: Incident.Status?,
        @Param("buildingId") buildingId: Long?,
        @Param("mode") mode: Incident.Mode?,
        @Param("fromTs") fromTs: OffsetDateTime?,
        @Param("toTs") toTs: OffsetDateTime?,
        pageable: Pageable,
    ): Page<Incident>
}
