package com.hereo.backend.stomp.scheduler

import com.hereo.backend.device.messaging.DemoOverrideService
import com.hereo.backend.device.messaging.LiveStateCache
import com.hereo.backend.device.service.HomeCacheService
import com.hereo.backend.entity.Incident
import com.hereo.backend.entity.PersonPosition
import com.hereo.backend.repository.IncidentRepository
import com.hereo.backend.stomp.dto.BuildingLiveSnapshot
import com.hereo.backend.stomp.dto.StompEnvelope
import org.slf4j.LoggerFactory
import org.springframework.messaging.simp.SimpMessagingTemplate
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import java.math.BigDecimal
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class BuildingLiveBroadcaster(
    private val incidentRepository: IncidentRepository,
    private val homeCacheService: HomeCacheService,
    private val liveStateCache: LiveStateCache,
    private val demoOverrideService: DemoOverrideService,
    private val messagingTemplate: SimpMessagingTemplate,
) {
    private val log = LoggerFactory.getLogger(BuildingLiveBroadcaster::class.java)

    @Scheduled(fixedRate = 500L)
    fun broadcast() {
        val activeIncidents = runCatching { incidentRepository.findAllByStatus(Incident.Status.ACTIVE) }
            .onFailure { log.warn("building-live active incidents fetch failed: {}", it.message) }
            .getOrNull() ?: return
        if (activeIncidents.isEmpty()) return

        val now = OffsetDateTime.now(ZoneOffset.UTC)
        activeIncidents.forEach { incident ->
            // Caffeine 캐시: 홈 목록은 정적 데이터, 500ms마다 DB 조회 → 캐시로 제거
            val homes = homeCacheService.getByBuildingId(incident.buildingId)
            val homeLives = homes.map { home ->
                val cached = liveStateCache.get(home.homeId)
                val state = when {
                    // 시연용 override 가 켜진 home 은 RESCUE/캐시 로직보다 우선해 재실 1명 전송
                    demoOverrideService.isEnabled(home.homeId) -> demoLiveState(now)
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

    // 시연용 재실 1명(중앙·안정) 고정 state. 캐시/DB 와 무관하게 전송값으로만 사용.
    private fun demoLiveState(now: OffsetDateTime): BuildingLiveSnapshot.LiveStateView =
        BuildingLiveSnapshot.LiveStateView(
            personCount = 1,
            status = "STABLE",
            personPositions = listOf(
                PersonPosition(
                    x = BigDecimal("0.5"),
                    y = BigDecimal("0.5"),
                    zoneId = null,
                    label = "재실",
                    confidence = BigDecimal.ONE,
                ),
            ),
            aliveEspNodes = emptyList(),
            lastSignalAt = now,
        )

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
