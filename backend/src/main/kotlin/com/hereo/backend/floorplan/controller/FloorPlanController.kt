package com.hereo.backend.floorplan.controller

import com.hereo.backend.floorplan.dto.CommitFloorPlanRequest
import com.hereo.backend.floorplan.dto.CommitFloorPlanResponse
import com.hereo.backend.floorplan.dto.FloorPlanResponse
import com.hereo.backend.floorplan.dto.PresignedUrlRequest
import com.hereo.backend.floorplan.dto.PresignedUrlResponse
import com.hereo.backend.floorplan.service.FloorPlanService
import jakarta.validation.Valid
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/floor-plans")
class FloorPlanController(
    private val floorPlanService: FloorPlanService,
) {

    @PostMapping("/presigned-url")
    fun issuePresignedUrl(
        @Valid @RequestBody request: PresignedUrlRequest,
    ): PresignedUrlResponse = floorPlanService.issuePresignedUrl(request)

    @PostMapping("/{floorPlanId}/commit")
    @ResponseStatus(HttpStatus.ACCEPTED)
    fun commit(
        @PathVariable floorPlanId: Long,
        @Valid @RequestBody request: CommitFloorPlanRequest,
    ): CommitFloorPlanResponse = floorPlanService.commit(floorPlanId, request)

    @GetMapping("/{floorPlanId}")
    fun get(@PathVariable floorPlanId: Long): FloorPlanResponse =
        floorPlanService.get(floorPlanId)
}
