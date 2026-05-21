package com.hereo.backend.floorplan.messaging

import org.slf4j.LoggerFactory
import org.springframework.amqp.AmqpRejectAndDontRequeueException
import org.springframework.amqp.rabbit.annotation.RabbitListener
import org.springframework.context.annotation.Profile
import org.springframework.stereotype.Component

@Component
@Profile("!cloud")
class OcrResultConsumer(
    private val ocrResultService: OcrResultService,
) {
    private val log = LoggerFactory.getLogger(OcrResultConsumer::class.java)

    @RabbitListener(queues = ["ocr.result"])
    fun consume(message: OcrResultMessage) {
        runCatching { ocrResultService.handle(message) }
            .onFailure {
                log.error(
                    "ocr.result handling failed: floorPlanId={}",
                    message.floorPlanId, it,
                )
                throw AmqpRejectAndDontRequeueException("ocr.result handle failed", it)
            }
    }
}
