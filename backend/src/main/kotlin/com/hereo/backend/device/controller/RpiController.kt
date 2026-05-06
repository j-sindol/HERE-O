package com.hereo.backend.device.controller

import com.hereo.backend.device.dto.RegisterRpiRequest
import com.hereo.backend.device.dto.RegisterRpiResponse
import com.hereo.backend.device.service.RpiService
import jakarta.validation.Valid
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.DeleteMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/homes/{homeId}/rpi")
class RpiController(
    private val rpiService: RpiService,
) {

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    fun register(
        @PathVariable homeId: String,
        @Valid @RequestBody request: RegisterRpiRequest,
    ): RegisterRpiResponse = rpiService.register(homeId, request)

    @DeleteMapping
    @ResponseStatus(HttpStatus.NO_CONTENT)
    fun delete(@PathVariable homeId: String) = rpiService.delete(homeId)
}
