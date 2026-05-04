package com.hereo.backend.device.dto

import jakarta.validation.Valid
import jakarta.validation.constraints.Min
import jakarta.validation.constraints.NotEmpty
import jakarta.validation.constraints.NotNull
import java.math.BigDecimal

data class RegisterEspNodesRequest(
    @field:NotEmpty
    @field:Valid
    val nodes: List<NodeSpec>,
) {
    data class NodeSpec(
        @field:NotNull
        @field:Min(1)
        val espNum: Int,

        @field:NotNull
        val x: BigDecimal,

        @field:NotNull
        val y: BigDecimal,
    )
}
