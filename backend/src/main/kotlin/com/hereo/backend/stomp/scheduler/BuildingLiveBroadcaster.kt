package com.hereo.backend.stomp.scheduler

import com.hereo.backend.device.messaging.LiveStateCache
import com.hereo.backend.entity.Incident
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import com.hereo.backend.stomp.dto.BuildingLiveSnapshot
import com.hereo.backend.stomp.dto.StompEnvelope
import org.slf4j.LoggerFactory
import org.springframework.messaging.simp.SimpMessagingTemplate
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class BuildingLiveBroadcaster(
    private val incidentRepository: IncidentRepository,
    private val homeRepository: HomeRepository,
    private val liveStateCache: LiveStateCache,
    private val messagingTemplate: SimpMessagingTemplate,
) {
    private val log = LoggerFactory.getLogger(BuildingLiveBroadcaster::class.java)

    @Scheduled(fixedRate = 500L)
    @Transactional(readOnly = true)
    fun broadcast() {
        val activeIncidents = runCatching { incidentRepository.findAllByStatus(Incident.Status.ACTIVE) }
            .onFailure { log.warn("building-live active incidents fetch failed: {}", it.message) }
            .getOrNull() ?: return
        if (activeIncidents.isEmpty()) return

        val now = OffsetDateTime.now(ZoneOffset.UTC)
        activeIncidents.forEach { incident ->
            val homes = homeRepository
                .findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(incident.buildingId)
            val homeLives = homes.map { home ->
                val cached = liveStateCache.get(home.homeId)
                val state = when {
                    incident.mode == Incident.Mode.RESCUE && home.homeId != incident.originHomeId -> null
                    cached == null -> null
                    else -> toView(cached)
                }
                BuildingLiveSnapshot.HomeLive(home.homeId, state)
            }

            val snapshot = BuildingLiveSnapshot(
                buildingId = incident.buildingId,
                incidentId = incident.incidentId!!,
                mode = incident.mode.name,
                homes = homeLives,
            )
            messagingTemplate.convertAndSend(
                "/topic/buildings/${incident.buildingId}/live",
                StompEnvelope(
                    type = "BUILDING_LIVE_SNAPSHOT",
                    timestamp = now,
                    data = snapshot,
                ),
            )
        }
    }

    private fun toView(state: LiveStateCache.LiveState): BuildingLiveSnapshot.LiveStateView =
        BuildingLiveSnapshot.LiveStateView(
            personCount = state.personCount,
            status = state.status,
            personPositions = state.personPositions,
            aliveEspNodes = state.aliveEspNodes.map {
                BuildingLiveSnapshot.AliveEspNodeView(
                    espNum = it.espNum,
                    x = it.x,
                    y = it.y,
                    lastSeenAt = it.lastSeenAt,
                )
            },
            lastSignalAt = state.lastSignalAt,
        )
}
