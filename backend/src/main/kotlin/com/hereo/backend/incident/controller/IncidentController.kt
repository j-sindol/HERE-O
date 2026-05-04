package com.hereo.backend.incident.controller

import com.hereo.backend.common.dto.PageResponse
import com.hereo.backend.entity.Incident
import com.hereo.backend.incident.dto.CloseIncidentResponse
import com.hereo.backend.incident.dto.IncidentDetailResponse
import com.hereo.backend.incident.dto.IncidentItem
import com.hereo.backend.incident.service.IncidentService
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController
import java.time.OffsetDateTime

@RestController
@RequestMapping("/incidents")
class IncidentController(
    private val incidentService: IncidentService,
) {

    @GetMapping
    fun search(
        @RequestParam(required = false) status: Incident.Status?,
        @RequestParam(required = false) buildingId: Long?,
        @RequestParam(required = false) mode: Incident.Mode?,
        @RequestParam(required = false) from: OffsetDateTime?,
        @RequestParam(required = false) to: OffsetDateTime?,
        @RequestParam(defaultValue = "0") page: Int,
        @RequestParam(defaultValue = "20") size: Int,
    ): PageResponse<IncidentItem> =
        incidentService.search(status, buildingId, mode, from, to, page, size)

    @GetMapping("/{incidentId}")
    fun getDetail(@PathVariable incidentId: Long): IncidentDetailResponse =
        incidentService.getDetail(incidentId)

    @PostMapping("/{incidentId}/close")
    fun close(@PathVariable incidentId: Long): CloseIncidentResponse =
        incidentService.close(incidentId)
}
