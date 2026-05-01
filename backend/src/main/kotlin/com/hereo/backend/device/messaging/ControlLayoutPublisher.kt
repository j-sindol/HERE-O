package com.hereo.backend.device.messaging

import org.springframework.stereotype.Component
import java.math.BigDecimal
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Component
class ControlLayoutPublisher(
    private val mqttPublisher: MqttPublisher,
) {
    fun publish(homeId: String, polygonJson: Any?, espNodes: List<EspNodeCoord>): Boolean {
        val topic = "hereo/$homeId/control/layout"
        val payload = mapOf(
            "home_id" to homeId,
            "floor_plan" to mapOf(
                "polygon_json" to (polygonJson ?: emptyMap<String, Any>())
            ),
            "esp_nodes" to espNodes.map {
                mapOf(
                    "esp_num" to it.espNum,
                    "x" to it.x,
                    "y" to it.y,
                )
            },
            "updated_at" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        return mqttPublisher.publishRetained(topic, payload)
    }

    data class EspNodeCoord(
        val espNum: Int,
        val x: BigDecimal,
        val y: BigDecimal,
    )
}
