package com.hereo.backend.entity

import java.math.BigDecimal

data class PersonPosition(
    val x: BigDecimal,
    val y: BigDecimal,
    val zoneId: String? = null,
    val label: String? = null,
    val confidence: BigDecimal? = null,
)
