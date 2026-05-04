package com.hereo.backend.device.messaging

import org.springframework.stereotype.Component
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class HomeAssignmentPublisher(
    private val mqttPublisher: MqttPublisher,
) {
    fun publish(serialNumber: String, homeId: String, deviceType: DeviceType): Boolean {
        val topic = topicOf(serialNumber)
        val payload = mapOf(
            "serial_number" to serialNumber,
            "home_id" to homeId,
            "device_type" to deviceType.name,
            "assigned_at" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        return mqttPublisher.publishRetained(topic, payload)
    }

    fun clearRetained(serialNumber: String): Boolean =
        mqttPublisher.publishRetained(topicOf(serialNumber), payload = null)

    private fun topicOf(serialNumber: String) = "hereo/device/$serialNumber/home-assignment"

    enum class DeviceType { RPI, FIRE_SENSOR }
}
