package com.hereo.backend.device.dto

import jakarta.validation.constraints.NotBlank
import jakarta.validation.constraints.Size

data class RegisterFireSensorRequest(
    @field:NotBlank
    @field:Size(max = 100)
    val serialNumber: String,
)
