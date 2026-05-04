package com.hereo.backend.incident.controller

import com.hereo.backend.incident.dto.RescueStartRequest
import com.hereo.backend.incident.dto.RescueStartResponse
import com.hereo.backend.incident.service.IncidentService
import jakarta.validation.Valid
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/homes/{homeId}/rescue")
class RescueController(
    private val incidentService: IncidentService,
) {

    @PostMapping("/start")
    @ResponseStatus(HttpStatus.ACCEPTED)
    fun start(
        @PathVariable homeId: String,
        @Valid @RequestBody request: RescueStartRequest,
    ): RescueStartResponse = incidentService.rescueStart(homeId, request)
}
