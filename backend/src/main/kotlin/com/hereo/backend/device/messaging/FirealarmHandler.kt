package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.entity.Incident
import com.hereo.backend.repository.FireSensorRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.dao.DataIntegrityViolationException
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

        val topicHomeId = topic.split("/").getOrNull(1)
        if (topicHomeId != parsed.homeId) {
            log.warn("homeId mismatch (topic vs payload): topic={}, payload={}", topicHomeId, parsed.homeId)
            return
        }

        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(parsed.homeId)
        if (home == null) {
            log.warn("firealarm for unknown home: homeId={}, serial={}", parsed.homeId, parsed.serialNumber)
            return
        }

        // 메시지 수신 자체가 디바이스 alive 신호이므로, 후속 처리 분기와 무관하게 갱신.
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

        // 동시 도착 firealarm 둘이 active==null 을 함께 읽고 둘 다 INSERT 시도하는 race 가능.
        // V3 partial unique index (uq_incident_active_per_building) 가 두 번째 INSERT 를 거부 →
        // 여기서 catch 하여 조용히 무시 (이미 다른 트랜잭션이 incident 를 만든 상태).
        val incident = try {
            incidentRepository.save(
                Incident(
                    buildingId = home.buildingId,
                    originHomeId = parsed.homeId,
                    mode = Incident.Mode.FIRE,
                    status = Incident.Status.ACTIVE,
                )
            )
        } catch (e: DataIntegrityViolationException) {
            log.info(
                "firealarm race detected, another transaction won: buildingId={}, homeId={}",
                home.buildingId, parsed.homeId,
            )
            return
        }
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
