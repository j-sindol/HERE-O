package com.hereo.backend.device.messaging

import org.springframework.stereotype.Component
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class ControlSystemPublisher(
    private val mqttPublisher: MqttPublisher,
) {
    fun publish(homeId: String, command: Command, mode: Mode): Boolean {
        val topic = "hereo/$homeId/control/system"
        val payload = mapOf(
            "home_id" to homeId,
            "command" to command.name,
            "mode" to mode.name,
            "timestamp" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        return mqttPublisher.publish(topic, payload, qos = 1, retained = false)
    }

    enum class Command { START_SCAN, STOP_SCAN }
    enum class Mode { FIRE, RESCUE, BASELINE_LEARNING, IDLE }
}
