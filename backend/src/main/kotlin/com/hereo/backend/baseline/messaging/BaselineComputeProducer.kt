package com.hereo.backend.baseline.messaging

import org.springframework.amqp.rabbit.core.RabbitTemplate
import org.springframework.stereotype.Component

@Component
class BaselineComputeProducer(
    private val rabbitTemplate: RabbitTemplate,
) {
    fun publish(message: BaselineComputeMessage) {
        rabbitTemplate.convertAndSend(EXCHANGE, ROUTING_KEY, message)
    }

    companion object {
        private const val EXCHANGE = "hereo.direct"
        private const val ROUTING_KEY = "baseline.compute"
    }
}
