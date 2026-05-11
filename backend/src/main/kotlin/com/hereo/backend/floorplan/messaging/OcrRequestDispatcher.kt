package com.hereo.backend.floorplan.messaging

import com.hereo.backend.config.OcrDispatchMode
import com.hereo.backend.config.OcrDispatchProperties
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Component

@Component
class OcrRequestDispatcher(
    private val properties: OcrDispatchProperties,
    private val ocrRequestProducer: OcrRequestProducer,
    private val ocrFastApiClient: OcrFastApiClient,
) {
    private val log = LoggerFactory.getLogger(OcrRequestDispatcher::class.java)

    fun dispatch(message: OcrRequestMessage) {
        when (properties.mode) {
            OcrDispatchMode.MQ -> ocrRequestProducer.publish(message)
            OcrDispatchMode.FASTAPI -> dispatchViaFastApi(message)
        }
    }

    private fun dispatchViaFastApi(message: OcrRequestMessage) {
        runCatching {
            val response = ocrFastApiClient.enqueue(message)
            log.info(
                "ocr.request dispatched via FastAPI: floorPlanId={}, publisher={}",
                message.floorPlanId,
                response.publisher ?: "unknown",
            )
        }.onFailure { ex ->
            if (!properties.fallbackToMq) {
                throw ex
            }
            log.warn(
                "FastAPI OCR dispatch failed; falling back to RabbitMQ: floorPlanId={}, cause={}",
                message.floorPlanId,
                ex.message,
            )
            ocrRequestProducer.publish(message)
        }
    }
}
