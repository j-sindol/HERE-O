package com.hereo.backend.device.messaging

import org.springframework.stereotype.Component

@Component
class ControlBaselinePublisher(
    private val mqttPublisher: MqttPublisher,
) {
    // TODO(EPIC 6.2): baseline.result Consumer 도입 시 device-server-spec §1.6 payload 스키마에 맞춘
    //   ControlBaselinePayload data class 로 타입 좁히기. 호출부에서 직렬화 실패가 컴파일 타임에 잡히도록.
    fun publish(homeId: String, payload: Any): Boolean {
        val topic = "hereo/$homeId/control/baseline"
        return mqttPublisher.publishRetained(topic, payload, qos = 1)
    }
}
