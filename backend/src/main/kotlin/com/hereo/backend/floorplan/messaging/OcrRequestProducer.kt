package com.hereo.backend.floorplan.messaging

interface OcrRequestProducer {
    fun publish(message: OcrRequestMessage)
}
