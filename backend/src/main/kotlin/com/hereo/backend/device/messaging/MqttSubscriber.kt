package com.hereo.backend.device.messaging

import jakarta.annotation.PostConstruct
import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended
import org.eclipse.paho.client.mqttv3.MqttClient
import org.eclipse.paho.client.mqttv3.MqttException
import org.eclipse.paho.client.mqttv3.MqttMessage
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Component

@Component
class MqttSubscriber(
    private val mqttClient: MqttClient,
    private val handlers: List<MqttTopicHandler>,
) {
    private val log = LoggerFactory.getLogger(MqttSubscriber::class.java)

    @PostConstruct
    fun init() {
        // cleanSession=false 로 broker 가 subscription 영속 유지하지만,
        // broker 측 세션이 만료/유실된 경우(혹은 운영 중 cleanSession 토글)에 대비한 안전망.
        // reconnect=true 로 재연결되면 모든 핸들러를 다시 subscribe (idempotent).
        mqttClient.setCallback(object : MqttCallbackExtended {
            override fun connectComplete(reconnect: Boolean, serverURI: String?) {
                log.info("MQTT connectComplete: reconnect={}, serverURI={}", reconnect, serverURI)
                if (reconnect) subscribeAll()
            }
            override fun connectionLost(cause: Throwable?) {
                log.warn("MQTT connection lost: {}", cause?.message)
            }
            override fun messageArrived(topic: String?, message: MqttMessage?) {
                // 토픽별 IMqttMessageListener 가 처리하므로 글로벌 콜백은 도달하지 않음
            }
            override fun deliveryComplete(token: IMqttDeliveryToken?) {}
        })
        subscribeAll()
    }

    private fun subscribeAll() {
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
