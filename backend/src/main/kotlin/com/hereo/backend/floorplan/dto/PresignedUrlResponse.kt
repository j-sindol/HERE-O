package com.hereo.backend.floorplan.dto

data class PresignedUrlResponse(
    val floorPlanId: Long,
    val planRef: String,
    val presignedUrl: String,
    val s3Key: String,
    val expiresIn: Long,
)
