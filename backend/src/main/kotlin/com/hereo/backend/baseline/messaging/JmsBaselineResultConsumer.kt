package com.hereo.backend.baseline.messaging

import org.slf4j.LoggerFactory
import org.springframework.context.annotation.Profile
import org.springframework.jms.annotation.JmsListener
import org.springframework.stereotype.Component

@Component
@Profile("cloud")
class JmsBaselineResultConsumer(
    private val baselineResultService: BaselineResultService,
) {
    private val log = LoggerFactory.getLogger(JmsBaselineResultConsumer::class.java)

    @JmsListener(destination = "baseline.result", containerFactory = "jmsListenerContainerFactory")
    fun consume(message: BaselineResultMessage) {
        runCatching { baselineResultService.handle(message) }
            .onFailure {
                log.error(
                    "baseline.result handling failed: sessionId={}, homeId={}",
                    message.sessionId, message.homeId, it,
                )
                // 예외 throw → JMS CLIENT_ACKNOWLEDGE 미호출 → 브로커 재전달 (최대 6회, 이후 DLQ)
                throw it
            }
    }
}
