package com.hereo.backend.floorplan.dto

import java.time.OffsetDateTime

data class FloorPlanResponse(
    val floorPlanId: Long,
    val buildingId: Long,
    val category: String,
    val typeCode: String,
    val planRef: String,
    val ocrStatus: String,
    val s3ImageUrl: String,
    val polygonJson: Any?,
    // Sprint 7: FLOOR pixel overlay. AI 산출 전까지 null.
    val displayOverlayUrl: String?,
    val zoneIndexUrl: String?,
    val zoneIndexMap: Map<String, String>?,
    val createdAt: OffsetDateTime,
    val updatedAt: OffsetDateTime,
)
