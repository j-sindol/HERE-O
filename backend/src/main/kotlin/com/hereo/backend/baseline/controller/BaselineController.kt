package com.hereo.backend.baseline.controller

import com.hereo.backend.baseline.dto.BaselineHistoryItem
import com.hereo.backend.baseline.dto.BaselineMetaResponse
import com.hereo.backend.baseline.dto.TriggerBaselineRequest
import com.hereo.backend.baseline.dto.TriggerBaselineResponse
import com.hereo.backend.baseline.service.BaselineService
import com.hereo.backend.common.dto.PageResponse
import jakarta.validation.Valid
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/homes/{homeId}/baseline")
class BaselineController(
    private val baselineService: BaselineService,
) {

    @PostMapping("/trigger")
    @ResponseStatus(HttpStatus.ACCEPTED)
    fun trigger(
        @PathVariable homeId: String,
        @Valid @RequestBody request: TriggerBaselineRequest,
    ): TriggerBaselineResponse = baselineService.trigger(homeId, request)

    @GetMapping
    fun getCurrent(@PathVariable homeId: String): BaselineMetaResponse =
        baselineService.getCurrent(homeId)

    @GetMapping("/history")
    fun getHistory(
        @PathVariable homeId: String,
        @RequestParam(defaultValue = "0") page: Int,
        @RequestParam(defaultValue = "20") size: Int,
    ): PageResponse<BaselineHistoryItem> = baselineService.getHistory(homeId, page, size)
}
