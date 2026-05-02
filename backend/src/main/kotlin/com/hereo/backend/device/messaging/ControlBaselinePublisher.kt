package com.hereo.backend.device.messaging

import com.hereo.backend.baseline.messaging.ControlBaselinePayload
import org.springframework.stereotype.Component

@Component
class ControlBaselinePublisher(
    private val mqttPublisher: MqttPublisher,
) {
    fun publish(homeId: String, payload: ControlBaselinePayload): Boolean {
        val topic = "hereo/$homeId/control/baseline"
        return mqttPublisher.publishRetained(topic, payload, qos = 1)
    }
}
