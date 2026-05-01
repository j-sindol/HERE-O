package com.hereo.backend.device.controller

import com.hereo.backend.device.dto.RegisterFireSensorRequest
import com.hereo.backend.device.dto.RegisterFireSensorResponse
import com.hereo.backend.device.service.FireSensorService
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
@RequestMapping("/homes/{homeId}/fire-sensor")
class FireSensorController(
    private val fireSensorService: FireSensorService,
) {

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    fun register(
        @PathVariable homeId: String,
        @Valid @RequestBody request: RegisterFireSensorRequest,
    ): RegisterFireSensorResponse = fireSensorService.register(homeId, request)

    @DeleteMapping
    @ResponseStatus(HttpStatus.NO_CONTENT)
    fun delete(@PathVariable homeId: String) {
        fireSensorService.delete(homeId)
    }
}
