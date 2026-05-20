package com.hereo.backend.demo.controller

import com.hereo.backend.device.messaging.DemoOverrideService
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/demo")
class DemoController(
    private val demoOverrideService: DemoOverrideService,
) {

    @PostMapping("/occupancy/{homeId}/toggle")
    fun toggleOccupancy(@PathVariable homeId: String): Map<String, Any> {
        val enabled = demoOverrideService.toggle(homeId)
        return mapOf("homeId" to homeId, "enabled" to enabled)
    }
}
