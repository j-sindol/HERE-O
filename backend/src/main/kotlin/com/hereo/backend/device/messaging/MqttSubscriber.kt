package com.hereo.backend.device.messaging

import jakarta.annotation.PostConstruct
import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended
import org.eclipse.paho.client.mqttv3.MqttClient
import org.eclipse.paho.client.mqttv3.MqttException
import org.eclipse.paho.client.mqttv3.MqttMessage
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.stereotype.Component
import java.util.concurrent.Executor

@Component
class MqttSubscriber(
    private val mqttClient: MqttClient,
    private val handlers: List<MqttTopicHandler>,
    @Qualifier("mqttHandlerExecutor") private val executor: Executor,
) {
    private val log = LoggerFactory.getLogger(MqttSubscriber::class.java)

    @PostConstruct
    fun init() {
        mqttClient.setCallback(object : MqttCallbackExtended {
            override fun connectComplete(reconnect: Boolean, serverURI: String?) {
                log.info("MQTT connectComplete: reconnect={}, serverURI={}", reconnect, serverURI)
                if (reconnect) subscribeAll()
            }
            override fun connectionLost(cause: Throwable?) {
                log.warn("MQTT connection lost: {}", cause?.message)
            }
            override fun messageArrived(topic: String?, message: MqttMessage?) {}
            override fun deliveryComplete(token: IMqttDeliveryToken?) {}
        })
        subscribeAll()
    }

    private fun subscribeAll() {
        handlers.forEach { handler ->
            try {
                mqttClient.subscribe(handler.topic, handler.qos) { topic, message ->
                    // 콜백 스레드는 수신만 담당, 실제 처리는 전용 스레드풀에서 병렬 실행
                    val payloadCopy = message.payload.copyOf()
                    executor.execute {
                        runCatching { handler.handle(topic, payloadCopy) }
                            .onFailure { log.error("MQTT handler error: topic={}", topic, it) }
                    }
                }
                log.info("MQTT subscribed: topic={}, qos={}", handler.topic, handler.qos)
            } catch (e: MqttException) {
                log.warn("MQTT subscribe failed: topic={}, reason={}", handler.topic, e.message)
            }
        }
    }
}
