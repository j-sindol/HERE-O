package com.hereo.backend.device.dto

import jakarta.validation.constraints.NotNull
import java.math.BigDecimal

data class UpdateEspNodeRequest(
    @field:NotNull
    val x: BigDecimal,

    @field:NotNull
    val y: BigDecimal,
)
