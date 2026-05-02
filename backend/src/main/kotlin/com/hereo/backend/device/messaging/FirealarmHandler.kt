package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.entity.Incident
import com.hereo.backend.repository.FireSensorRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime
import kotlin.jvm.optionals.getOrNull

@Component
class FirealarmHandler(
    private val homeRepository: HomeRepository,
    private val incidentRepository: IncidentRepository,
    private val fireSensorRepository: FireSensorRepository,
    private val controlSystemPublisher: ControlSystemPublisher,
    @Qualifier("mqttObjectMapper") private val objectMapper: ObjectMapper,
) : MqttTopicHandler {

    private val log = LoggerFactory.getLogger(FirealarmHandler::class.java)

    override val topic: String = "hereo/+/event/firealarm"
    override val qos: Int = 1

    @Transactional
    override fun handle(topic: String, payload: ByteArray) {
        val parsed = objectMapper.readValue(payload, FirealarmPayload::class.java)
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(parsed.homeId)
        if (home == null) {
            log.warn("firealarm for unknown home: homeId={}, serial={}", parsed.homeId, parsed.serialNumber)
            return
        }

        fireSensorRepository.findById(parsed.serialNumber).getOrNull()?.let {
            it.lastSeenAt = parsed.timestamp
        }

        val active = incidentRepository.findFirstByBuildingIdAndStatusOrderByStartedAtDesc(
            home.buildingId, Incident.Status.ACTIVE
        )
        if (active != null) {
            log.info(
                "firealarm ignored — already ACTIVE incident: buildingId={}, originHomeId={}, newHomeId={}",
                home.buildingId, active.originHomeId, parsed.homeId,
            )
            return
        }

        val incident = incidentRepository.save(
            Incident(
                buildingId = home.buildingId,
                originHomeId = parsed.homeId,
                mode = Incident.Mode.FIRE,
                status = Incident.Status.ACTIVE,
            )
        )
        log.info(
            "firealarm → incident created: incidentId={}, buildingId={}, originHomeId={}",
            incident.incidentId, home.buildingId, parsed.homeId,
        )

        val homes = homeRepository
            .findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(home.buildingId)
        homes.forEach { h ->
            val published = controlSystemPublisher.publish(
                homeId = h.homeId,
                command = ControlSystemPublisher.Command.START_SCAN,
                mode = ControlSystemPublisher.Mode.FIRE,
            )
            if (!published) {
                log.warn(
                    "control/system START_SCAN publish failed: incidentId={}, homeId={}",
                    incident.incidentId, h.homeId,
                )
            }
        }
    }

    data class FirealarmPayload(
        val homeId: String,
        val serialNumber: String,
        val timestamp: OffsetDateTime,
    )
}
