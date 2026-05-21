package com.hereo.backend.baseline.messaging

import org.slf4j.LoggerFactory
import org.springframework.amqp.AmqpRejectAndDontRequeueException
import org.springframework.amqp.rabbit.annotation.RabbitListener
import org.springframework.context.annotation.Profile
import org.springframework.stereotype.Component

@Component
@Profile("!cloud")
class BaselineResultConsumer(
    private val baselineResultService: BaselineResultService,
) {
    private val log = LoggerFactory.getLogger(BaselineResultConsumer::class.java)

    @RabbitListener(queues = ["baseline.result"])
    fun consume(message: BaselineResultMessage) {
        runCatching { baselineResultService.handle(message) }
            .onFailure {
                log.error(
                    "baseline.result handling failed: sessionId={}, homeId={}",
                    message.sessionId, message.homeId, it,
                )
                // requeue 시 무한 루프 위험. DLQ 도입 전까지는 drop. (DLQ 작업은 EPIC 1.3 후속)
                throw AmqpRejectAndDontRequeueException("baseline.result handle failed", it)
            }
    }
}
