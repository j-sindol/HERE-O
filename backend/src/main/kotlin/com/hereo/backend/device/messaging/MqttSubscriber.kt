package com.hereo.backend.device.messaging

import jakarta.annotation.PostConstruct
import org.eclipse.paho.client.mqttv3.MqttClient
import org.eclipse.paho.client.mqttv3.MqttException
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Component

@Component
class MqttSubscriber(
    private val mqttClient: MqttClient,
    private val handlers: List<MqttTopicHandler>,
) {
    private val log = LoggerFactory.getLogger(MqttSubscriber::class.java)

    @PostConstruct
    fun subscribeAll() {
        handlers.forEach { handler ->
            try {
                mqttClient.subscribe(handler.topic, handler.qos) { topic, message ->
                    runCatching { handler.handle(topic, message.payload) }
                        .onFailure { log.error("MQTT handler error: topic={}", topic, it) }
                }
                log.info("MQTT subscribed: topic={}, qos={}", handler.topic, handler.qos)
            } catch (e: MqttException) {
                log.warn("MQTT subscribe failed: topic={}, reason={}", handler.topic, e.message)
            }
        }
    }
}
