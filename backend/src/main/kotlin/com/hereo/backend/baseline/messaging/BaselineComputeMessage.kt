package com.hereo.backend.baseline.messaging

import java.time.OffsetDateTime
import java.util.UUID

data class BaselineComputeMessage(
    val sessionId: UUID,
    val homeId: String,
    val s3RawCsiKey: String,
    val s3RawCsiUrl: String,
    val nFrames: Int,
    val nNodes: Int,
    val nSubcarriers: Int,
    val requestedAt: OffsetDateTime,
)
