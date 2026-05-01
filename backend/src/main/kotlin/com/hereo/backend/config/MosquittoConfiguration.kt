package com.hereo.backend.config

import jakarta.annotation.PreDestroy
import org.eclipse.paho.client.mqttv3.MqttClient
import org.eclipse.paho.client.mqttv3.MqttConnectOptions
import org.eclipse.paho.client.mqttv3.MqttException
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration

@Configuration
@EnableConfigurationProperties(MqttProperties::class)
class MosquittoConfiguration(private val props: MqttProperties) {

    private val log = LoggerFactory.getLogger(MosquittoConfiguration::class.java)

    @Autowired
    private lateinit var managedClient: MqttClient

    @Bean
    fun mqttClient(): MqttClient {
        val brokerUrl = "tcp://${props.host}:${props.port}"
        val client = MqttClient(brokerUrl, props.clientId, MemoryPersistence())
        val options = MqttConnectOptions().apply {
            isAutomaticReconnect = props.automaticReconnect
            isCleanSession = false
            connectionTimeout = props.connectionTimeoutSeconds
            keepAliveInterval = props.keepAliveSeconds
            if (props.username.isNotBlank()) {
                userName = props.username
                password = props.password.toCharArray()
            }
        }
        try {
            client.connect(options)
            log.info("MQTT broker connected: {}", brokerUrl)
        } catch (e: MqttException) {
            log.warn("MQTT broker connection failed (auto-reconnect will retry): {}", e.message)
        }
        return client
    }

    @PreDestroy
    fun shutdown() {
        try {
            if (managedClient.isConnected) {
                managedClient.disconnect()
            }
            managedClient.close()
            log.info("MQTT broker disconnected on shutdown")
        } catch (e: MqttException) {
            log.warn("MQTT shutdown error: {}", e.message)
        }
    }
}
