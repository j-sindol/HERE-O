package com.hereo.backend.device.dto

import java.time.OffsetDateTime

data class RegisterRpiResponse(
    val homeId: String,
    val rpi: RpiInfo,
    val registeredAt: OffsetDateTime,
    val homeAssignmentPublished: Boolean,
) {
    data class RpiInfo(
        val rpiDeviceId: String,
    )
}
