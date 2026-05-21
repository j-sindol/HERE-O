package com.hereo.backend.baseline.messaging

import org.springframework.amqp.rabbit.core.RabbitTemplate
import org.springframework.context.annotation.Profile
import org.springframework.stereotype.Component

@Component
@Profile("!cloud")
class RabbitBaselineComputeProducer(
    private val rabbitTemplate: RabbitTemplate,
) : BaselineComputeProducer {

    override fun publish(message: BaselineComputeMessage) {
        rabbitTemplate.convertAndSend(EXCHANGE, ROUTING_KEY, message)
    }

    companion object {
        private const val EXCHANGE = "hereo.direct"
        private const val ROUTING_KEY = "baseline.compute"
    }
}
