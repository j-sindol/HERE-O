package com.hereo.backend.floorplan.messaging

import java.time.OffsetDateTime

data class OcrRequestMessage(
    val floorPlanId: Long,
    val buildingId: Long,
    val category: String,
    val s3ImageKey: String,
    val s3ImageUrl: String,
    val requestedAt: OffsetDateTime,
)
