package com.hereo.backend.incident.scheduler

import com.hereo.backend.device.messaging.LiveStateCache
import com.hereo.backend.entity.Incident
import com.hereo.backend.entity.IncidentOccupancySnapshot
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentOccupancySnapshotRepository
import com.hereo.backend.repository.IncidentRepository
import org.slf4j.LoggerFactory
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class IncidentSnapshotScheduler(
    private val liveStateCache: LiveStateCache,
    private val homeRepository: HomeRepository,
    private val incidentRepository: IncidentRepository,
    private val snapshotRepository: IncidentOccupancySnapshotRepository,
) {
    private val log = LoggerFactory.getLogger(IncidentSnapshotScheduler::class.java)

    @Scheduled(fixedRate = 10_000L)
    @Transactional
    fun saveSnapshots() {
        val states = liveStateCache.snapshot()
        if (states.isEmpty()) return

        val homes = homeRepository.findAllById(states.keys).associateBy { it.homeId }
        val buildingIds = homes.values.map { it.buildingId }.distinct()
        val activeIncidents = buildingIds.mapNotNull { bid ->
            incidentRepository
                .findFirstByBuildingIdAndStatusOrderByStartedAtDesc(bid, Incident.Status.ACTIVE)
                ?.let { bid to it }
        }.toMap()
        if (activeIncidents.isEmpty()) return

        val now = OffsetDateTime.now(ZoneOffset.UTC)
        val snapshots = states.mapNotNull { (homeId, state) ->
            val home = homes[homeId] ?: return@mapNotNull null
            val incident = activeIncidents[home.buildingId] ?: return@mapNotNull null
            val vital = runCatching { IncidentOccupancySnapshot.VitalStatus.valueOf(state.status) }
                .getOrDefault(IncidentOccupancySnapshot.VitalStatus.UNKNOWN)
            IncidentOccupancySnapshot(
                incidentId = incident.incidentId!!,
                homeId = homeId,
                snapshotAt = now,
                personCount = state.personCount,
                vitalStatus = vital,
                personPositions = state.personPositions,
                aliveNodeEspNums = state.aliveEspNodes.map { it.espNum }.toIntArray(),
            )
        }
        if (snapshots.isNotEmpty()) {
            snapshotRepository.saveAll(snapshots)
            log.debug("incident occupancy snapshots saved: count={}", snapshots.size)
        }
    }
}
