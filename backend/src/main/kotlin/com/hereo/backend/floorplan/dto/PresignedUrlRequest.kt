package com.hereo.backend.floorplan.dto

import com.hereo.backend.entity.FloorPlan
import jakarta.validation.constraints.NotBlank
import jakarta.validation.constraints.NotNull
import jakarta.validation.constraints.Size

data class PresignedUrlRequest(
    @field:NotNull
    val buildingId: Long,

    @field:NotNull
    val category: FloorPlan.Category,

    @field:NotBlank
    @field:Size(max = 20)
    val typeCode: String,

    @field:NotBlank
    @field:Size(max = 255)
    val fileName: String,

    @field:NotBlank
    @field:Size(max = 100)
    val contentType: String,
)
