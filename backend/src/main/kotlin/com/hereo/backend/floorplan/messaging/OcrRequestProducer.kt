package com.hereo.backend.floorplan.messaging

import org.springframework.amqp.rabbit.core.RabbitTemplate
import org.springframework.stereotype.Component

@Component
class OcrRequestProducer(
    private val rabbitTemplate: RabbitTemplate,
) {
    fun publish(message: OcrRequestMessage) {
        rabbitTemplate.convertAndSend(EXCHANGE, ROUTING_KEY, message)
    }

    companion object {
        private const val EXCHANGE = "hereo.direct"
        private const val ROUTING_KEY = "ocr.request"
    }
}
