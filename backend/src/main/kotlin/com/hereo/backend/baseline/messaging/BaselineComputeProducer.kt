package com.hereo.backend.baseline.messaging

interface BaselineComputeProducer {
    fun publish(message: BaselineComputeMessage)
}
