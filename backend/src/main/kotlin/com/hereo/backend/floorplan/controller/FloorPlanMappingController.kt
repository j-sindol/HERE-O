package com.hereo.backend.floorplan.controller

import com.hereo.backend.floorplan.dto.MapFloorPlanRequest
import com.hereo.backend.floorplan.dto.MapFloorPlanResponse
import com.hereo.backend.floorplan.dto.PatchHomePlanRequest
import com.hereo.backend.floorplan.dto.PatchHomePlanResponse
import com.hereo.backend.floorplan.service.FloorPlanService
import jakarta.validation.Valid
import org.springframework.web.bind.annotation.PatchMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RestController

@RestController
class FloorPlanMappingController(
    private val floorPlanService: FloorPlanService,
) {

    @PostMapping("/buildings/{buildingId}/floors/{floorNumber}/plan")
    fun mapFloorPlan(
        @PathVariable buildingId: Long,
        @PathVariable floorNumber: Int,
        @Valid @RequestBody request: MapFloorPlanRequest,
    ): MapFloorPlanResponse =
        floorPlanService.mapFloorPlanToFloor(buildingId, floorNumber, request.floorPlanId)

    @PatchMapping("/homes/{homeId}/plan")
    fun patchHomePlan(
        @PathVariable homeId: String,
        @Valid @RequestBody request: PatchHomePlanRequest,
    ): PatchHomePlanResponse =
        floorPlanService.patchHomePlan(homeId, request)
}
