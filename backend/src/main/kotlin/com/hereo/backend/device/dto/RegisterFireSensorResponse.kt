package com.hereo.backend.device.dto

import java.time.OffsetDateTime

data class RegisterFireSensorResponse(
    val homeId: String,
    val fireSensor: FireSensorInfo,
    val registeredAt: OffsetDateTime,
    val homeAssignmentPublished: Boolean,
) {
    data class FireSensorInfo(
        val serialNumber: String,
    )
}
