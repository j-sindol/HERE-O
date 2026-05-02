package com.hereo.backend.stomp.scheduler

import com.hereo.backend.entity.Incident
import com.hereo.backend.incident.dto.IncidentItem
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.IncidentRepository
import com.hereo.backend.stomp.dto.FireBuildingsSnapshot
import com.hereo.backend.stomp.dto.StompEnvelope
import org.slf4j.LoggerFactory
import org.springframework.messaging.simp.SimpMessagingTemplate
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class FireBuildingsBroadcaster(
    private val incidentRepository: IncidentRepository,
    private val buildingRepository: BuildingRepository,
    private val messagingTemplate: SimpMessagingTemplate,
) {
    private val log = LoggerFactory.getLogger(FireBuildingsBroadcaster::class.java)

    // 500ms 주기 polling이라 IncidentService.search() 의 paginated/N+1 보강 경로는 무거움
    // → repo 직접 조회 + 빌딩 bulk lookup 만으로 가볍게 변환 (이벤트 기반은 추후 작업)
    @Scheduled(fixedRate = 500L)
    @Transactional(readOnly = true)
    fun broadcast() {
        val incidents = runCatching {
            incidentRepository.findAllByStatus(Incident.Status.ACTIVE)
        }.onFailure { log.warn("fire-buildings active incidents fetch failed: {}", it.message) }
            .getOrNull() ?: return

        val buildingIds = incidents.map { it.buildingId }.distinct()
        val buildings = if (buildingIds.isEmpty()) emptyMap()
                        else buildingRepository.findAllById(buildingIds)
                            .mapNotNull { b -> b.buildingId?.let { it to b } }
                            .toMap()

        val items = incidents.map { i ->
            val b = buildings[i.buildingId]
            IncidentItem(
                incidentId = i.incidentId!!,
                buildingId = i.buildingId,
                buildingName = b?.name ?: "",
                address = b?.address ?: "",
                mode = i.mode.name,
                status = i.status.name,
                startedAt = i.startedAt!!,
                endedAt = i.endedAt,
                // TODO(EPIC 5): occupancy snapshot 도입 후 max(snapshot.snapshotAt) 사용
                lastUpdatedAt = i.endedAt ?: i.startedAt!!,
                ignitionHomeId = i.originHomeId,
                // TODO(EPIC 5): occupancy enrichment에서 최근 스냅샷 기준 distinct home 수 계산
                activeHomeCount = 0,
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
