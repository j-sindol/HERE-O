package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.entity.PersonPosition
import com.hereo.backend.repository.EspNodeRepository
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import java.math.BigDecimal
import java.time.OffsetDateTime

@Component
class OccupancyHandler(
    private val espNodeRepository: EspNodeRepository,
    private val liveStateCache: LiveStateCache,
    @Qualifier("mqttObjectMapper") private val objectMapper: ObjectMapper,
) : MqttTopicHandler {

    private val log = LoggerFactory.getLogger(OccupancyHandler::class.java)

    override val topic: String = "hereo/+/event/occupancy"
    override val qos: Int = 0

    @Transactional(readOnly = true)
    override fun handle(topic: String, payload: ByteArray) {
        val parsed = try {
            objectMapper.readValue(payload, OccupancyPayload::class.java)
        } catch (e: Exception) {
            log.warn("occupancy payload parse failed: topic={}, error={}", topic, e.message)
            return
        }

        val topicHomeId = topic.split("/").getOrNull(1)
        if (topicHomeId != parsed.homeId) {
            log.warn("occupancy homeId mismatch: topic={}, payload={}", topicHomeId, parsed.homeId)
            return
        }

        val espNodes = if (parsed.aliveNode.isEmpty()) emptyList()
                       else espNodeRepository.findAllByHomeIdAndEspNumIn(parsed.homeId, parsed.aliveNode)

        // TODO(추후): floor_plan polygonJson 기반 polygon zone 매핑 → zoneId/label/confidence 채우기.
        //   MVP는 좌표만 그대로 전달.
        val personPositions = parsed.locationZone.map {
            PersonPosition(x = it.x, y = it.y)
        }

        val aliveEspNodes = espNodes.map {
            LiveStateCache.AliveEspNode(
                espNum = it.espNum,
                x = it.x,
                y = it.y,
                lastSeenAt = parsed.timestamp,
            )
        }

        liveStateCache.put(
            parsed.homeId,
            LiveStateCache.LiveState(
                personCount = parsed.personCount,
                status = parsed.status,
                personPositions = personPositions,
                aliveEspNodes = aliveEspNodes,
                lastSignalAt = parsed.timestamp,
            ),
        )
    }

    data class OccupancyPayload(
        val homeId: String,
        val personCount: Int,
        val status: String,
        val locationZone: List<LocationZonePoint>,
        val aliveNode: List<Int>,
        val timestamp: OffsetDateTime,
    )

    data class LocationZonePoint(
        val x: BigDecimal,
        val y: BigDecimal,
    )
}
