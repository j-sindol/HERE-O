package com.hereo.backend.floorplan.messaging

import org.springframework.context.annotation.Profile
import org.springframework.jms.core.JmsTemplate
import org.springframework.stereotype.Component

@Component
@Profile("cloud")
class JmsOcrRequestProducer(
    private val jmsTemplate: JmsTemplate,
) : OcrRequestProducer {

    override fun publish(message: OcrRequestMessage) {
        jmsTemplate.convertAndSend(QUEUE, message)
    }

    companion object {
        private const val QUEUE = "ocr.request"
    }
}
