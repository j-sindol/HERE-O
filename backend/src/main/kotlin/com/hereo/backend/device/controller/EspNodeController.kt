package com.hereo.backend.device.controller

import com.hereo.backend.device.dto.EspPowerOnResponse
import com.hereo.backend.device.dto.RegisterEspNodesRequest
import com.hereo.backend.device.dto.RegisterEspNodesResponse
import com.hereo.backend.device.dto.UpdateEspNodeRequest
import com.hereo.backend.device.dto.UpdateEspNodeResponse
import com.hereo.backend.device.service.EspNodeService
import jakarta.validation.Valid
import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.DeleteMapping
import org.springframework.web.bind.annotation.PatchMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/homes/{homeId}/esp-nodes")
class EspNodeController(
    private val espNodeService: EspNodeService,
) {

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    fun registerBulk(
        @PathVariable homeId: String,
        @Valid @RequestBody request: RegisterEspNodesRequest,
    ): RegisterEspNodesResponse = espNodeService.registerBulk(homeId, request)

    @PatchMapping("/{espNum}")
    fun update(
        @PathVariable homeId: String,
        @PathVariable espNum: Int,
        @Valid @RequestBody request: UpdateEspNodeRequest,
    ): UpdateEspNodeResponse = espNodeService.update(homeId, espNum, request)

    @DeleteMapping("/{espNum}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    fun delete(
        @PathVariable homeId: String,
        @PathVariable espNum: Int,
    ) {
        espNodeService.delete(homeId, espNum)
    }

    @PostMapping("/power-on")
    fun powerOn(
        @PathVariable homeId: String,
    ): EspPowerOnResponse = espNodeService.powerOn(homeId)
}
