package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.device.service.HomeCacheService
import com.hereo.backend.entity.Incident
import com.hereo.backend.repository.FireSensorRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.dao.DataIntegrityViolationException
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import org.springframework.transaction.support.TransactionSynchronization
import org.springframework.transaction.support.TransactionSynchronizationManager
import java.time.OffsetDateTime
import kotlin.jvm.optionals.getOrNull

@Component
class FirealarmHandler(
    private val homeRepository: HomeRepository,
    private val incidentRepository: IncidentRepository,
    private val fireSensorRepository: FireSensorRepository,
    private val homeCacheService: HomeCacheService,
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

        // Caffeine 캐시로 홈 목록 조회 (DB 쿼리 없음)
        val homes = homeCacheService.getByBuildingId(home.buildingId)
        val incidentId = incident.incidentId!!

        // MQTT publish를 트랜잭션 커밋 이후에 실행한다.
        // 이전: @Transactional 안에서 N번 publish → DB 커넥션을 publish 완료까지 점유
        // 개선: 커밋 후 publish → DB 커넥션 즉시 반납, 정합성 보장 (DB에 incident 없으면 publish 안 됨)
        TransactionSynchronizationManager.registerSynchronization(object : TransactionSynchronization {
            override fun afterCommit() {
                homes.forEach { h ->
                    val published = controlSystemPublisher.publish(
                        homeId = h.homeId,
                        command = ControlSystemPublisher.Command.START_SCAN,
                        mode = ControlSystemPublisher.Mode.FIRE,
                    )
                    if (!published) {
                        log.warn(
                            "control/system START_SCAN publish failed: incidentId={}, homeId={}",
                            incidentId, h.homeId,
                        )
                    }
                }
            }
        })
    }

    data class FirealarmPayload(
        val homeId: String,
        val serialNumber: String,
        val timestamp: OffsetDateTime,
    )
}
