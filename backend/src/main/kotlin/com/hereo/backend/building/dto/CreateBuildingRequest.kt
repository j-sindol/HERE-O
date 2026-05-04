package com.hereo.backend.building.dto

import jakarta.validation.Valid
import jakarta.validation.constraints.Min
import jakarta.validation.constraints.NotBlank
import jakarta.validation.constraints.NotEmpty
import jakarta.validation.constraints.Size

data class CreateBuildingRequest(
    @field:NotBlank
    @field:Size(max = 200)
    val name: String,

    @field:NotBlank
    @field:Size(max = 500)
    val address: String,

    @field:NotEmpty
    @field:Valid
    val floors: List<FloorSpec>,
) {
    data class FloorSpec(
        @field:Min(1)
        val floorNumber: Int,

        @field:Min(1)
        val homeCount: Int,
    )
}
