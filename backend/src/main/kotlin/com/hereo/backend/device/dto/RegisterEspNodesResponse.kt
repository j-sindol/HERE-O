package com.hereo.backend.device.dto

import java.math.BigDecimal
import java.time.OffsetDateTime

data class RegisterEspNodesResponse(
    val homeId: String,
    val nodes: List<NodeInfo>,
    val layoutPublished: Boolean,
) {
    data class NodeInfo(
        val espNum: Int,
        val x: BigDecimal,
        val y: BigDecimal,
        val registeredAt: OffsetDateTime,
    )
}
