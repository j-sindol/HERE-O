package com.hereo.backend.stomp.dto

import com.hereo.backend.entity.PersonPosition
import java.math.BigDecimal
import java.time.OffsetDateTime

data class BuildingLiveSnapshot(
    val buildingId: Long,
    val incidentId: Long,
    val mode: String,
    val homes: List<HomeLive>,
) {
    data class HomeLive(
        val homeId: String,
        val liveState: LiveStateView?,
    )

    data class LiveStateView(
        val personCount: Int,
        val status: String,
        val personPositions: List<PersonPosition>,
        val aliveEspNodes: List<AliveEspNodeView>,
        val lastSignalAt: OffsetDateTime,
    )

    data class AliveEspNodeView(
        val espNum: Int,
        val x: BigDecimal,
        val y: BigDecimal,
        val lastSeenAt: OffsetDateTime,
    )
}
