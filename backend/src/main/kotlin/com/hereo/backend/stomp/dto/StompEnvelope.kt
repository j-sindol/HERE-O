package com.hereo.backend.stomp.dto

import java.time.OffsetDateTime

data class StompEnvelope<T>(
    val type: String,
    val timestamp: OffsetDateTime,
    val data: T,
)
