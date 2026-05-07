package com.hereo.backend.device.messaging

import org.springframework.stereotype.Component
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class ControlEspPowerPublisher(
    private val mqttPublisher: MqttPublisher,
) {
    fun publishOn(homeId: String): Boolean {
        val topic = "hereo/$homeId/control/esp/on"
        val payload = mapOf(
            "home_id" to homeId,
            "command" to "ESP_ON",
            "timestamp" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        return mqttPublisher.publish(topic, payload, qos = 1, retained = false)
    }
}
