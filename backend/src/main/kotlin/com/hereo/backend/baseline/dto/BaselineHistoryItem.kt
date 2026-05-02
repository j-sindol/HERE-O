package com.hereo.backend.baseline.dto

import com.fasterxml.jackson.annotation.JsonInclude
import java.math.BigDecimal
import java.time.OffsetDateTime

@JsonInclude(JsonInclude.Include.NON_NULL)
data class BaselineHistoryItem(
    val baselineVersion: Int,
    val calibratedAt: OffsetDateTime?,
    val varianceExplained: BigDecimal?,
    val status: String,
    val triggerReason: String,
)
