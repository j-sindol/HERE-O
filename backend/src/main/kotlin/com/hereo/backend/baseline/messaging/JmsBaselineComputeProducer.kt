package com.hereo.backend.baseline.messaging

import org.springframework.context.annotation.Profile
import org.springframework.jms.core.JmsTemplate
import org.springframework.stereotype.Component

@Component
@Profile("cloud")
class JmsBaselineComputeProducer(
    private val jmsTemplate: JmsTemplate,
) : BaselineComputeProducer {

    override fun publish(message: BaselineComputeMessage) {
        jmsTemplate.convertAndSend(QUEUE, message)
    }

    companion object {
        private const val QUEUE = "baseline.compute"
    }
}
