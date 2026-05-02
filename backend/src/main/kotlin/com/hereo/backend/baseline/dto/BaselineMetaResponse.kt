package com.hereo.backend.baseline.dto

import java.math.BigDecimal
import java.time.OffsetDateTime

data class BaselineMetaResponse(
    val homeId: String,
    val baselineVersion: Int,
    val calibratedAt: OffsetDateTime?,
    val nLinks: Int,
    val nSubcarriers: Int,
    val nModes: Int,
    val varianceExplained: BigDecimal?,
    val status: String,
)
