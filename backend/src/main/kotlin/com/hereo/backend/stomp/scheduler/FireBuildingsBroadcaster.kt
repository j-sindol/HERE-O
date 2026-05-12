package com.hereo.backend.stomp.scheduler

import com.hereo.backend.building.service.BuildingCacheService
import com.hereo.backend.device.messaging.LiveStateCache
import com.hereo.backend.device.service.HomeCacheService
import com.hereo.backend.entity.Incident
import com.hereo.backend.incident.dto.IncidentItem
import com.hereo.backend.repository.IncidentRepository
import com.hereo.backend.stomp.dto.FireBuildingsSnapshot
import com.hereo.backend.stomp.dto.StompEnvelope
import org.slf4j.LoggerFactory
import org.springframework.messaging.simp.SimpMessagingTemplate
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class FireBuildingsBroadcaster(
    private val incidentRepository: IncidentRepository,
    private val buildingCacheService: BuildingCacheService,
    private val homeCacheService: HomeCacheService,
    private val liveStateCache: LiveStateCache,
    private val messagingTemplate: SimpMessagingTemplate,
) {
    private val log = LoggerFactory.getLogger(FireBuildingsBroadcaster::class.java)

    @Scheduled(fixedRate = 500L)
    fun broadcast() {
        val incidents = runCatching {
            incidentRepository.findAllByStatus(Incident.Status.ACTIVE)
        }.onFailure { log.warn("fire-buildings active incidents fetch failed: {}", it.message) }
            .getOrNull() ?: return

        val items = incidents.map { i ->
            // Caffeine 캐시: 빌딩·홈 정보는 정적 데이터, 500ms마다 DB 조회 → 캐시로 제거
            val b = buildingCacheService.getById(i.buildingId)
            val homes = homeCacheService.getByBuildingId(i.buildingId)
            // RESCUE 모드는 originHomeId 단독 스캔 — 다른 home의 캐시 데이터 오염 방지
            val scanHomeIds = if (i.mode == Incident.Mode.RESCUE) setOf(i.originHomeId)
                              else homes.map { it.homeId }.toSet()
            val liveStates = homes.filter { it.homeId in scanHomeIds }
                .mapNotNull { liveStateCache.get(it.homeId) }
            IncidentItem(
                incidentId = i.incidentId!!,
                buildingId = i.buildingId,
                buildingName = b?.name ?: "",
                address = b?.address ?: "",
                mode = i.mode.name,
                status = i.status.name,
                startedAt = i.startedAt!!,
                endedAt = i.endedAt,
                lastUpdatedAt = liveStates.mapNotNull { it.lastSignalAt }.maxOrNull()
                    ?: i.endedAt ?: i.startedAt!!,
                ignitionHomeId = i.originHomeId,
                activeHomeCount = liveStates.count { it.personCount > 0 },
                signalLoss = i.signalLoss,
            )
        }

        messagingTemplate.convertAndSend(
            TOPIC,
            StompEnvelope(
                type = "FIRE_BUILDINGS_SNAPSHOT",
                timestamp = OffsetDateTime.now(ZoneOffset.UTC),
                data = FireBuildingsSnapshot(items = items),
            ),
        )
    }

    companion object {
        private const val TOPIC = "/topic/fire-buildings"
    }
}
