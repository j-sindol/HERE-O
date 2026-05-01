package com.hereo.backend.floorplan.controller

import com.hereo.backend.floorplan.dto.PresignedUrlRequest
import com.hereo.backend.floorplan.dto.PresignedUrlResponse
import com.hereo.backend.floorplan.service.FloorPlanService
import jakarta.validation.Valid
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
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
}
