package com.hereo.backend.building.controller

import com.hereo.backend.building.dto.BuildingDetailResponse
import com.hereo.backend.building.dto.BuildingSearchItem
import com.hereo.backend.building.dto.CreateBuildingRequest
import com.hereo.backend.building.dto.CreateBuildingResponse
import com.hereo.backend.building.service.BuildingService
import com.hereo.backend.common.dto.PageResponse
import jakarta.validation.Valid
import org.springframework.data.domain.PageRequest
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.DeleteMapping
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/buildings")
class BuildingController(
    private val buildingService: BuildingService,
) {

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    fun create(@Valid @RequestBody request: CreateBuildingRequest): CreateBuildingResponse =
        buildingService.create(request)

    @DeleteMapping("/{buildingId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    fun delete(@PathVariable buildingId: Long) {
        buildingService.softDelete(buildingId)
    }

    @GetMapping
    fun search(
        @RequestParam(required = false) query: String?,
        @RequestParam(defaultValue = "0") page: Int,
        @RequestParam(defaultValue = "20") size: Int,
    ): PageResponse<BuildingSearchItem> =
        buildingService.search(query, page, size)

    @GetMapping("/{buildingId}")
    fun getDetail(@PathVariable buildingId: Long): BuildingDetailResponse =
        buildingService.getDetail(buildingId)
}
