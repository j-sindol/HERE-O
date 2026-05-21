package com.hereo.backend.floorplan.messaging

import org.slf4j.LoggerFactory
import org.springframework.context.annotation.Profile
import org.springframework.jms.annotation.JmsListener
import org.springframework.stereotype.Component

@Component
@Profile("cloud")
class JmsOcrResultConsumer(
    private val ocrResultService: OcrResultService,
) {
    private val log = LoggerFactory.getLogger(JmsOcrResultConsumer::class.java)

    @JmsListener(destination = "ocr.result", containerFactory = "jmsListenerContainerFactory")
    fun consume(message: OcrResultMessage) {
        runCatching { ocrResultService.handle(message) }
            .onFailure {
                log.error("ocr.result handling failed: floorPlanId={}", message.floorPlanId, it)
                throw it
            }
    }
}
