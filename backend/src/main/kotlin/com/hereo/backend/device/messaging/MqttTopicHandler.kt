package com.hereo.backend.device.messaging

interface MqttTopicHandler {
    val topic: String
    val qos: Int get() = 1
    fun handle(topic: String, payload: ByteArray)
}
