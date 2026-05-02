package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.repository.RpiDeviceRepository
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.stereotype.Component
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime

@Component
class HealthcheckHandler(
    private val rpiDeviceRepository: RpiDeviceRepository,
    @Qualifier("mqttObjectMapper") private val objectMapper: ObjectMapper,
) : MqttTopicHandler {

    private val log = LoggerFactory.getLogger(HealthcheckHandler::class.java)

    override val topic: String = "hereo/+/status/healthcheck"
    override val qos: Int = 1

    @Transactional
    override fun handle(topic: String, payload: ByteArray) {
        val parsed = objectMapper.readValue(payload, HealthcheckPayload::class.java)

        val topicHomeId = topic.split("/").getOrNull(1)
        if (topicHomeId != parsed.homeId) {
            log.warn("homeId mismatch (topic vs payload): topic={}, payload={}", topicHomeId, parsed.homeId)
            return
        }

        val rpi = rpiDeviceRepository.findByHomeId(parsed.homeId)
        if (rpi == null) {
            log.debug("healthcheck for unknown home: homeId={}", parsed.homeId)
            return
        }
        rpi.lastSeenAt = parsed.timestamp
    }

    data class HealthcheckPayload(
        val homeId: String,
        val timestamp: OffsetDateTime,
    )
}
