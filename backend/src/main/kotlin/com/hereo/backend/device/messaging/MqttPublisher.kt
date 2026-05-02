package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import org.eclipse.paho.client.mqttv3.MqttClient
import org.eclipse.paho.client.mqttv3.MqttException
import org.eclipse.paho.client.mqttv3.MqttMessage
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.stereotype.Component

@Component
class MqttPublisher(
    private val mqttClient: MqttClient,
    @Qualifier("mqttObjectMapper") private val mqttObjectMapper: ObjectMapper,
) {
    private val log = LoggerFactory.getLogger(MqttPublisher::class.java)

    fun publishRetained(topic: String, payload: Any?, qos: Int = 1): Boolean =
        publish(topic, payload, qos, retained = true)

    fun publish(topic: String, payload: Any?, qos: Int = 1, retained: Boolean = false): Boolean = try {
        ensureConnected()
        val bytes = when (payload) {
            null -> ByteArray(0)
            is ByteArray -> payload
            else -> mqttObjectMapper.writeValueAsBytes(payload)
        }
        val message = MqttMessage(bytes).apply {
            this.qos = qos
            this.isRetained = retained
        }
        mqttClient.publish(topic, message)
        true
    } catch (e: Exception) {
        log.error("MQTT publish failed: topic={}", topic, e)
        false
    }

    private fun ensureConnected() {
        if (!mqttClient.isConnected) {
            try {
                mqttClient.reconnect()
            } catch (e: MqttException) {
                log.warn("MQTT reconnect attempt failed: {}", e.message)
            }
        }
    }
}
