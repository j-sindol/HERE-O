package com.hereo.backend.stomp.scheduler

import com.hereo.backend.entity.Incident
import com.hereo.backend.incident.service.IncidentService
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
    private val incidentService: IncidentService,
    private val messagingTemplate: SimpMessagingTemplate,
) {
    private val log = LoggerFactory.getLogger(FireBuildingsBroadcaster::class.java)

    @Scheduled(fixedRate = 500L)
    fun broadcast() {
        val page = runCatching {
            incidentService.search(
                status = Incident.Status.ACTIVE,
                buildingId = null,
                mode = null,
                from = null,
                to = null,
                pageNumber = 0,
                pageSize = MAX_ACTIVE,
            )
        }.onFailure { log.warn("fire-buildings snapshot fetch failed: {}", it.message) }
            .getOrNull() ?: return

        messagingTemplate.convertAndSend(
            TOPIC,
            StompEnvelope(
                type = "FIRE_BUILDINGS_SNAPSHOT",
                timestamp = OffsetDateTime.now(ZoneOffset.UTC),
                data = FireBuildingsSnapshot(items = page.items),
            ),
        )
    }

    companion object {
        private const val TOPIC = "/topic/fire-buildings"
        private const val MAX_ACTIVE = 100
    }
}
