package com.hereo.backend.config

import org.springframework.boot.context.properties.ConfigurationProperties

@ConfigurationProperties(prefix = "mqtt")
data class MqttProperties(
    val host: String,
    val port: Int,
    val clientId: String,
    val username: String,
    val password: String,
    val connectionTimeoutSeconds: Int,
    val keepAliveSeconds: Int,
    val automaticReconnect: Boolean,
)
