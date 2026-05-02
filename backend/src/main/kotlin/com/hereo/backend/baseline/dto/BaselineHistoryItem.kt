package com.hereo.backend.baseline.dto

import java.math.BigDecimal
import java.time.OffsetDateTime

data class BaselineHistoryItem(
    val baselineVersion: Int,
    val calibratedAt: OffsetDateTime?,
    val varianceExplained: BigDecimal?,
    val status: String,
    val triggerReason: String,
)
