package com.hereo.backend.incident.dto

import jakarta.validation.constraints.NotBlank
import jakarta.validation.constraints.Size

data class RescueStartRequest(
    @field:NotBlank
    @field:Size(max = 100)
    val reason: String,
)
