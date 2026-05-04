package com.hereo.backend.device.dto

import java.math.BigDecimal
import java.time.OffsetDateTime

data class UpdateEspNodeResponse(
    val homeId: String,
    val espNum: Int,
    val x: BigDecimal,
    val y: BigDecimal,
    val updatedAt: OffsetDateTime,
    val layoutPublished: Boolean,
)
